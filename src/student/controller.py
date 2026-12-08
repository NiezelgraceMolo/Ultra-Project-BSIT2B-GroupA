"""
Determine the agent's next action based on the current world snapshot.

The controller explores possible actions using breadth-first search
to find a safe route toward the exit while considering artifact
rewards, enemy penalties, patrol movements, and turn restrictions.

The selected route is stored as a sequence of actions, which are
returned individually as the game progresses.
"""

from collections import deque
from math import lcm
from src.api import WorldAction, WorldActionType, WorldSnapshot

MOVES = (
    (WorldActionType.MOVE_NORTH, -1, 0),
    (WorldActionType.MOVE_SOUTH, 1, 0),
    (WorldActionType.MOVE_WEST, 0, -1),
    (WorldActionType.MOVE_EAST, 0, 1),
)
Cell = tuple[int, int] 
SearchState = tuple[Cell, frozenset[str], frozenset[str], int] 

class AgentController:

    def __init__(self) -> None:
        """
        Initialize the controller's action plan and planning context.

        The action plan is stored in a deque containing the upcoming
        actions that the agent intends to execute. The context stores
        the level and gameplay conditions under which the plan was
        generated.

        This method is responsible for establishing the initial internal
        state of the controller, allowing it to reuse an existing plan
        across multiple turns instead of performing a new search every
        time an action is requested.

        Returns:
            None: Initializes the instance attributes without returning
            a value.
        """
        self._plan = deque() 
        self._context = None

    def choose_action(self, state: WorldSnapshot, agent_id: str) -> WorldAction:
        """
        Determine the next action that the agent should execute based
        on the current world snapshot.

        Construct the current gameplay context and search state, then
        determine whether the existing action plan is still applicable.
        Generate a new plan if the context has changed, the plan is
        empty, or the expected state does not match the actual state.

        This method serves as the main public interface of the controller
        and is responsible for coordinating the planning process and
        providing the game engine with one action per turn.

        Args:
            state (WorldSnapshot): The current immutable observation
                of the game environment.
            agent_id (str): The unique identifier of the agent being
                controlled.

        Returns:
            WorldAction: The next action removed from the front of
                the action plan.

        Raises:
            RuntimeError: If no safe and legal action plan leading
                to the exit can be found.
        """
        
        # Group the game conditions that affect route planning and
        # score evaluation for comparison across subsequent turns.
        context = (state.level, state.allowed_actions, state.max_turns,
                   state.deadline_turn, state.base_points, state.deduction_rate,
                   state.baseline_cost, state.zero_score_excess, agent_id)

        # Extract the current situation to serve as the starting
        # state if a new search is required.
        initial = self._search_state(state)

        # Recalculate the plan if the game conditions have changed,
        # the existing plan is empty, or the observed turn and search
        # state no longer match the next planned action.
        #
        # Check whether the plan is empty before accessing its first
        # entry to prevent an IndexError through short-circuit evaluation.
        if (self._context != context 
            or not self._plan 
            or self._plan[0][:2] != (state.turn, initial)): 

            # Generate a replacement plan from the current search state.
            self._plan = self._search(state, initial)

            # Save the conditions associated with the new plan.
            self._context = context
       
        if not self._plan:
            raise RuntimeError("No safe legal action can reach the exit from this state.")

        # Remove the first planned entry and return only its WorldAction.
        return self._plan.popleft()[2]

    @staticmethod
    def _cell(position):
        return (position.row, position.column)

    @staticmethod
    def _patrol_period(state):
        period = 1 #The number of turns before a movement pattern repeats.
        for patrol in state.level.patrols:
            period = lcm(period, patrol.period) 
        return period

    @classmethod
    def _search_state(cls, state):
        return (cls._cell(state.agent_position), frozenset(state.collected_artifact_ids),
                frozenset(state.defeated_enemy_ids), state.turn % cls._patrol_period(state))

    @classmethod
    def _prepare(cls, state):
        """Index entities and walkable neighbors once per search."""
        graph = {}
        for row, line in enumerate(state.terrain.terrain_rows):
            for column, symbol in enumerate(line):
                if symbol == '.':
                    graph[(row, column)] = []
        allowed = set(state.allowed_actions)
        for row, column in graph:
            for actionType, dr, dc in MOVES:
                neighbor = (row + dr, column + dc)
                if neighbor in graph and actionType in allowed:
                    graph[(row, column)].append((actionType, neighbor))
        artifacts = {}
        rewards = {}
        for artifact in state.level.artifacts:
            cell = cls._cell(artifact.position)
            artifacts.setdefault(cell, []).append(artifact.artifact_id)
            rewards[artifact.artifact_id] = artifact.value
        patrolIDs = set()
        for patrol in state.level.patrols:
            patrolIDs.add(patrol.enemy_id)
        enemies = {}
        penalties = {}
        for enemy in state.level.enemies:
            penalties[enemy.enemy_id] = enemy.encounter_penalty
            if enemy.enemy_id not in patrolIDs:
                enemies.setdefault(cls._cell(enemy.position), []).append(enemy.enemy_id)
        return graph, artifacts, enemies, rewards, penalties, allowed

    @classmethod
    def _patrol_cells(cls, state, phase, cache):
        if phase not in cache:
            cells = set()
            for patrol in state.level.patrols:
                index = (patrol.initial_phase + phase) % patrol.period
                cells.add(cls._cell(patrol.positions[index]))
            cache[phase] = cells
        return cache[phase]

    @staticmethod
    def _total(identities, values, cache):
        if identities not in cache:
            total = 0
            for identity in identities:
                total += values[identity]
            cache[identities] = total
        return cache[identities]

    @staticmethod
    def _rank(state, actions, reward, penalty):
        cost = actions + penalty
        excess = max(0, cost - state.baseline_cost)
        points = 0
        if cost >= state.baseline_cost and excess < state.zero_score_excess:
            points = max(0, state.base_points + reward - state.deduction_rate * excess)
        # Larger tuple wins: highest points, then lowest cost, then fewest actions.
        return (points, -cost, -actions)

    @staticmethod
    def _can_continue(state, nextTurn):
        return (nextTurn < state.max_turns and
                (state.deadline_turn is None or nextTurn < state.deadline_turn))

    @staticmethod
    def _movement_actions(current, graph, enemies, patrolNow, patrolNext, nextPhase):
        position, collected, defeated, _ = current
        actions = []
        for actionType, destination in graph[position]:
            if destination in patrolNow or destination in patrolNext:
                continue
            blocked = False
            for identity in enemies.get(destination, []):
                if identity not in defeated:
                    blocked = True
                    break
            if not blocked:
                actions.append((WorldAction(actionType), (destination, collected, defeated, nextPhase)))
        return actions

    @staticmethod
    def _stationary_actions(current, artifacts, enemies, allowed, patrolNext, nextPhase):
        position, collected, defeated, _ = current
        actions = []
        if position in patrolNext:
            return actions
        if WorldActionType.COLLECT in allowed:
            for identity in artifacts.get(position, []):
                if identity not in collected:
                    nextCollected = collected | {identity}
                    actions.append((WorldAction(WorldActionType.COLLECT, target_id=identity),
                                    (position, nextCollected, defeated, nextPhase)))
        if WorldActionType.ENGAGE in allowed:
            row, column = position
            for _, dr, dc in MOVES:
                for identity in enemies.get((row + dr, column + dc), []):
                    if identity not in defeated:
                        nextDefeated = defeated | {identity}
                        actions.append((WorldAction(WorldActionType.ENGAGE, target_id=identity),
                                        (position, collected, nextDefeated, nextPhase)))
        if WorldActionType.WAIT in allowed:
            actions.append((WorldAction(WorldActionType.WAIT), (position, collected, defeated, nextPhase)))
        return actions

    @classmethod
    def _search(cls, state, initial):
        """BFS visits each equivalent state at its earliest reachable turn."""
        graph, artifacts, enemies, rewards, penalties, allowed = cls._prepare(state)
        period = cls._patrol_period(state)
        exitPosition = cls._cell(state.exit_position)
        patrolCache, rewardCache, penaltyCache = {}, {}, {}
        pending = deque([initial])
        elapsed = {initial: 0}
        parents = {initial: None}
        bestState = None
        bestRank = None
        while pending:
            current = pending.popleft()
            position, collected, defeated, phase = current
            turns = elapsed[current]
            absoluteTurn = state.turn + turns
            if position == exitPosition and WorldActionType.EXIT in allowed:
                reward = cls._total(collected, rewards, rewardCache)
                penalty = cls._total(defeated, penalties, penaltyCache)
                rank = cls._rank(state, absoluteTurn + 1, reward, penalty)
                if bestRank is None or rank > bestRank:
                    bestRank, bestState = rank, current
            if not cls._can_continue(state, absoluteTurn + 1):
                continue
            nextPhase = (phase + 1) % period
            patrolNow = cls._patrol_cells(state, phase, patrolCache)
            patrolNext = cls._patrol_cells(state, nextPhase, patrolCache)
            actions = cls._movement_actions(current, graph, enemies, patrolNow, patrolNext, nextPhase)
            actions.extend(cls._stationary_actions(current, artifacts, enemies, allowed, patrolNext, nextPhase))
            for action, nextState in actions:
                if nextState in elapsed:
                    continue
                elapsed[nextState] = turns + 1
                parents[nextState] = (current, action)
                pending.append(nextState)
        if bestState is None:
            return deque()
        return cls._build_plan(state.turn, bestState, parents, elapsed)

    @staticmethod
    def _build_plan(startTurn, destination, parents, elapsed):
        """Trace parents backwards once and include the explicit EXIT action."""
        plan = deque()
        plan.append((startTurn + elapsed[destination], destination, WorldAction(WorldActionType.EXIT)))
        current = destination
        while parents[current] is not None:
            parent, action = parents[current]
            plan.appendleft((startTurn + elapsed[parent], parent, action))
            current = parent
        return plan

