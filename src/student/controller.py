
#Pick the next move for the agent using the current game state.

#The controller uses breadth-first search to test possible moves and
#find a safe way to the exit. While searching, it checks artifact points,
#enemy penalties, moving patrols, and turn limits.

#Once a good route is found, the actions are saved in order and given
#out one by one on each turn.


from collections import deque
from math import lcm
from src.api import WorldAction, WorldActionType, WorldSnapshot

# Possible step directions: (action type, row change, column change).
MOVES = (
    (WorldActionType.MOVE_NORTH, -1, 0),
    (WorldActionType.MOVE_SOUTH, 1, 0),
    (WorldActionType.MOVE_WEST, 0, -1),
    (WorldActionType.MOVE_EAST, 0, 1),
)

# A grid spot written as (row, column).
Cell = tuple[int, int]

# Everything needed to tell two search situations apart:
# (agent spot, collected artifact IDs, defeated enemy IDs, patrol cycle step).
SearchState = tuple[Cell, frozenset[str], frozenset[str], int]


class AgentController:

    def __init__(self) -> None:
        # Start with an empty queue of planned actions and no saved game setup.
        # Saving the plan lets the agent reuse steps across turns instead of
        # running a new search on every single turn.
        self._plan = deque()
        self._context = None

    def choose_action(self, state: WorldSnapshot, agent_id: str) -> WorldAction:
        # Bundle together the game rules, level data, and scoring settings
        # so we can tell if anything important changed since we made our plan.
        context = (state.level, state.allowed_actions, state.max_turns,
                   state.deadline_turn, state.base_points, state.deduction_rate,
                   state.baseline_cost, state.zero_score_excess, agent_id)

        # Read the agent's current situation to use as the starting point for search.
        initial = self._search_state(state)

        # Build a brand-new plan if the game context changed, if we have no
        # planned actions left, or if the next planned step does not match the
        # current turn and state. Checking `not self._plan` first avoids indexing
        # into an empty queue.
        if (self._context != context
            or not self._plan
            or self._plan[0][:2] != (state.turn, initial)):

            # Search from the current state and remember which context produced it.
            self._plan = self._search(state, initial)
            self._context = context

        # If search found no safe path to the exit, raise an error instead of
        # crashing later on an empty queue.
        if not self._plan:
            raise RuntimeError("No safe legal action can reach the exit from this state.")

        # Take the first planned step off the front of the queue and return its action.
        return self._plan.popleft()[2]

    @staticmethod
    def _cell(position) -> tuple[int, int]:
        # Turn a position object into a plain (row, column) tuple.
        return (position.row, position.column)

    @staticmethod
    def _patrol_period(state):
        # Find the smallest number of turns after which every patrol lines up
        # with its starting cycle again using the least common multiple (lcm).
        period = 1
        for patrol in state.level.patrols:
            period = lcm(period, patrol.period)
        return period

    #creates the initial node of the state-space graph.
    @classmethod
    def _search_state(cls, state) ->SearchState:
        # Wrap the CURRENT position, collected artifacts, defeated enemies, and
        # repeating patrol phase into a hashable tuple for search tracking.
        # Using `turn % period` keeps the cycle bounded instead of growing forever.
        return (cls._cell(state.agent_position), frozenset(state.collected_artifact_ids),
                frozenset(state.defeated_enemy_ids), state.turn % cls._patrol_period(state))

    @classmethod
    def _prepare(cls, state):
        # Find every walkable floor tile ('.') and build a map of valid moves
        # to neighboring floor tiles that are allowed in this game.
        graph = {}

        #establishes vertices
        for row, line in enumerate(state.terrain.terrain_rows):
            for column, symbol in enumerate(line):
                if symbol == '.':
                    graph[(row, column)] = []
        
        allowed = set(state.allowed_actions)

        #establishes edges
        for row, column in graph:
            for actionType, dr, dc in MOVES:
                neighbor = (row + dr, column + dc)
                
                if neighbor in graph and actionType in allowed:
                    graph[(row, column)].append((actionType, neighbor))

        # Group artifact IDs by tile location and save each artifact's point reward.
        artifacts = {}
        rewards = {}
       
        for artifact in state.level.artifacts:
            cell = cls._cell(artifact.position)
           
            artifacts.setdefault(cell, []).append(artifact.artifact_id)
            rewards[artifact.artifact_id] = artifact.value

        # Collect IDs of enemies that move on patrols so we do not treat them
        # as standing still in one spot.
        patrolIDs = set()
        for patrol in state.level.patrols:
            patrolIDs.add(patrol.enemy_id)

        # Store encounter penalties for all enemies, and group non-patrolling
        # enemies by their fixed tile location.
        enemies = {}
        penalties = {}
       
        for enemy in state.level.enemies:
            penalties[enemy.enemy_id] = enemy.encounter_penalty
            
            if enemy.enemy_id not in patrolIDs:
                enemies.setdefault(cls._cell(enemy.position), []).append(enemy.enemy_id)
       
        return graph, artifacts, enemies, rewards, penalties, allowed

    @classmethod
    def _patrol_cells(cls, state, phase, cache):
        # Look up or compute all tiles occupied by patrols at a given cycle step.
        # Caching avoids recalculating patrol positions repeatedly for the same phase.
        if phase not in cache:
            cells = set()
           
            for patrol in state.level.patrols:
                index = (patrol.initial_phase + phase) % patrol.period
               
                cells.add(cls._cell(patrol.positions[index]))
            
            cache[phase] = cells
        
        return cache[phase]

    @staticmethod
    def _total(identities, values, cache) ->int:
        # Add up reward or penalty values for a set of artifact or enemy IDs,
        # saving the sum in a cache so repeated states do not recompute it.
        if identities not in cache:
            total = 0
            
            for identity in identities:
                total += values[identity]
          
            cache[identities] = total
        
        return cache[identities]

    #determines how desirable a completed route is.
    @staticmethod
    def _rank(state, actions, reward, penalty):
        # Calculate total cost (actions taken plus enemy penalties) and see how
        # far it goes past `baseline_cost`. If cost is within the allowed score
        # window, compute final points after deductions; otherwise score is 0.
        # Return a tuple where higher values win: more points first, then lower
        # cost, then fewer actions.
        cost = actions + penalty
        excess = max(0, cost - state.baseline_cost)
        points = 0
       
        if cost >= state.baseline_cost and excess < state.zero_score_excess:
            points = max(0, state.base_points + reward - state.deduction_rate * excess)
        
        return (points, -cost, -actions)

    @staticmethod
    def _can_continue(state, nextTurn) ->bool:
        # Return True only if taking another turn stays within `max_turns` and
        # before `deadline_turn` (if a deadline exists).
        return (nextTurn < state.max_turns and
                (state.deadline_turn is None or nextTurn < state.deadline_turn))

    @staticmethod
    def _movement_actions(current, graph, enemies, patrolNow, patrolNext, nextPhase):
        # Find safe step moves to nearby tiles. Skip a destination if a patrol
        # is on it now or moving onto it next, or if an undefeated standing enemy
        # is blocking it.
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
        # Find valid actions that keep the agent on its current tile for one turn:
        # picking up uncollected artifacts here, attacking an adjacent undefeated
        # enemy, or waiting. If a patrol will land on this tile next turn, do not
        # stay put here.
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
        # Run breadth-first search (BFS) so states are explored in order of
        # fewest turns taken. Along the way, evaluate any state standing on the
        # exit that can exit, keep the highest-ranked route, and expand
        # unvisited states while turns remain.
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
            # Pop the earliest-reached state so we process turns in order.
            
            current = pending.popleft()
            position, collected, defeated, phase = current
            turns = elapsed[current]
            absoluteTurn = state.turn + turns

            # If we are at the exit and EXIT is allowed, score this exit route
            # and save it if it beats the best route found so far.
            if position == exitPosition and WorldActionType.EXIT in allowed:
                reward = cls._total(collected, rewards, rewardCache)
                penalty = cls._total(defeated, penalties, penaltyCache)
                rank = cls._rank(state, absoluteTurn + 1, reward, penalty)
               
                if bestRank is None or rank > bestRank:
                    bestRank, bestState = rank, current

            # Stop exploring further steps from here if turn limits would be exceeded.
            if not cls._can_continue(state, absoluteTurn + 1):
                continue

            # Advance the patrol cycle by one step and gather safe movement and
            # stationary actions available from the current state.
            nextPhase = (phase + 1) % period
            patrolNow = cls._patrol_cells(state, phase, patrolCache)
            patrolNext = cls._patrol_cells(state, nextPhase, patrolCache)
            actions = cls._movement_actions(current, graph, enemies, patrolNow, patrolNext, nextPhase)
            actions.extend(cls._stationary_actions(current, artifacts, enemies, allowed, patrolNext, nextPhase))

            # Record each newly reached state with its turn count and parent link,
            # then push it onto the queue to explore later.
            for action, nextState in actions:
                if nextState in elapsed:
                    continue
                elapsed[nextState] = turns + 1
                parents[nextState] = (current, action)
                pending.append(nextState)

        # Return an empty queue if no route reached the exit.
        if bestState is None:
            return deque()
        return cls._build_plan(state.turn, bestState, parents, elapsed)

    @staticmethod
    def _build_plan(startTurn, destination, parents, elapsed):
        # Start at the best exit state, add the final EXIT action, and follow
        # parent pointers backward to the start, inserting earlier steps at the
        # front so the queue runs from first action to last.
        
        plan = deque()
        plan.append((startTurn + elapsed[destination], destination, WorldAction(WorldActionType.EXIT)))
        current = destination
        
        while parents[current] is not None:
            parent, action = parents[current]
            plan.appendleft((startTurn + elapsed[parent], parent, action))
            current = parent
        return plan