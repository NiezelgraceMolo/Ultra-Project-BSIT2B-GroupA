"""TODO: select one public action from each immutable world observation."""
from collections import deque
from heapq import heappush, heappop
from src.api import WorldAction, WorldActionType as Action, WorldSnapshot

MOVES = ((Action.MOVE_NORTH,-1,0),(Action.MOVE_SOUTH,1,0),
         (Action.MOVE_WEST,0,-1),(Action.MOVE_EAST,0,1))


class AgentController:
    """A new controller is constructed for each run; arrival still needs EXIT."""
    # Explicit resource bounds: completion-first search, then reward optimization.
    COMPLETION_LIMIT = 100_000
    REWARD_LIMIT = 100_000

    def __init__(self) -> None:
        self._plan = deque()
        self._expected = None
        self._level = None

    def choose_action(self, state: WorldSnapshot, agent_id: str) -> WorldAction:
        # Return an exact WorldAction; illegal responses are rejected, not changed to WAIT.
        
        if agent_id != state.agent_id:
            raise ValueError("Agent identity mismatch")
        current = ((state.agent_position.row, state.agent_position.column),
                   frozenset(state.collected_artifact_ids),
                   frozenset(state.defeated_enemy_ids), state.turn)
        horizon = min(state.max_turns, state.deadline_turn or state.max_turns)
        signature = (current, state.allowed_actions, horizon,
                     state.base_points,state.deduction_rate,state.baseline_cost,state.zero_score_excess)
        if self._level != state.level or self._expected != signature or not self._plan:
            model = _PlanningModel(state)
            self._plan = deque(self._search(model))
            self._level = state.level
        if self._plan:
            action, next_node = self._plan.popleft()
            self._expected = (next_node, *signature[1:])
            return action
        # No certified completion found within the budget. Choose a legal
        # continuing action closest to the exit rather than inventing a move.
        model = _PlanningModel(state)
        options = list(model.successors(model.initial, collect=False))
        if options:
            bestOption = options[0]
            for option in options[1:]:
                if model.lower_cost(option[1]) < model.lower_cost(bestOption[1]):
                    bestOption = option
            return bestOption[0]
        if Action.EXIT in model.allowed and model.initial[0] == model.exit:
            return WorldAction(Action.EXIT)
        if Action.WAIT in model.allowed:
            return WorldAction.wait()
        raise RuntimeError("No safe legal action found")

    def _search(self, model):
        # Dijkstra/A* first finds a cheap completion without optional rewards.
        baseline = self._explore(model, False, self.COMPLETION_LIMIT, None)
        if Action.COLLECT not in model.allowed or not model.artifacts:
            return baseline[1] if baseline else []
        improved = self._explore(model, True, self.REWARD_LIMIT, baseline)
        return improved[1] if improved else []

    @staticmethod
    def _explore(m, collect, limit, incumbent):
        start = m.initial
        heap = []
        # Each state records position, collected IDs, defeated IDs and turn.
        parent = {start: None}
        best = incumbent
        serial = 0
        AgentController._push_state(heap, m, start, collect, serial)
        expanded = 0
        while heap and expanded < limit:
            neg_bound, _, _, node = heappop(heap)
            if collect and best and -neg_bound < best[0][0]:
                break
            expanded += 1
            pos, _, _, turn = node
            if pos == m.exit and Action.EXIT in m.allowed and turn < m.horizon:
                final = (pos,node[1],node[2],turn+1)
                rank = m.rank(final)
                if best is None or rank > best[0]:
                    path = [(WorldAction(Action.EXIT),final)]
                    cursor = node
                    while parent[cursor] is not None:
                        previous, action = parent[cursor]
                        path.append((action,cursor)); cursor = previous
                    best = rank, path[::-1]
                if not collect:
                    return best
            for action, nxt, _ in m.successors(node,collect):
                if nxt in parent or nxt[3]+m.distance.get(nxt[0],float('inf'))+1 > m.horizon:
                    continue
                if collect and best and m.upper_score(nxt) < best[0][0]:
                    continue
                parent[nxt] = node, action
                serial += 1
                AgentController._push_state(heap, m, nxt, collect, serial)
        return best

    @staticmethod
    def _push_state(heap, model, node, collect, serial):
        lowerCost = model.lower_cost(node)
        priority = -model.upper_score(node) if collect else lowerCost
        heappush(heap, (priority, lowerCost, serial, node))


class _PlanningModel:
    """Pure prediction model; never modifies the authoritative world."""
    def __init__(self,s):
        self.s = s
        self.allowed = set(s.allowed_actions)
        self.horizon = min(s.max_turns,s.deadline_turn or s.max_turns)
        self.exit = (s.exit_position.row,s.exit_position.column)
        self.artifacts = s.level.artifacts
        patrol_ids = {p.enemy_id for p in s.level.patrols}
        self.enemies = tuple(e for e in s.level.enemies if e.enemy_id not in patrol_ids)
        self.initial = ((s.agent_position.row,s.agent_position.column),
            frozenset(s.collected_artifact_ids),
            frozenset(s.defeated_enemy_ids),s.turn)
        self.graph = {}
        for row, symbols in enumerate(s.terrain.terrain_rows):
            for column, symbol in enumerate(symbols):
                if symbol == '.':
                    self.graph[(row, column)] = []
        for row, column in self.graph:
            for action, dr, dc in MOVES:
                neighbor = (row + dr, column + dc)
                if neighbor in self.graph:
                    self.graph[(row, column)].append((action, neighbor))
        self._penalties = {enemy.enemy_id: enemy.encounter_penalty for enemy in self.enemies}
        self._rewards = {artifact.artifact_id: artifact.value for artifact in self.artifacts}
        self._cost_cache = {}
        self._reward_cache = {}
        self.distance = self._distances()
        self._patrol_cache = {}
        observations = {o.enemy_id:o for o in s.enemy_observations}
        self.patrols = tuple((p, (observations[p.enemy_id].phase-s.turn)%p.period
                              if p.enemy_id in observations and observations[p.enemy_id].phase is not None
                              else p.initial_phase) for p in s.level.patrols)
        self.total_reward = sum(a.value for a in self.artifacts)

    def _distances(self):
        # Reverse BFS honors the permitted movement directions.
        reverse = {p:[] for p in self.graph}
        for p,edges in self.graph.items():
            for action,q in edges:
                if action in self.allowed: reverse[q].append(p)
        distance = {self.exit:0}; queue = deque([self.exit])
        while queue:
            p = queue.popleft()
            for q in reverse[p]:
                if q not in distance: distance[q]=distance[p]+1; queue.append(q)
        return distance

    def _patrol_positions(self,turn):
        if turn not in self._patrol_cache:
            self._patrol_cache[turn] = {(p.positions[(phase+turn)%p.period].row,
                p.positions[(phase+turn)%p.period].column) for p,phase in self.patrols}
        return self._patrol_cache[turn]

    def cost(self,node):
        defeated = node[2]
        if defeated not in self._cost_cache:
            self._cost_cache[defeated] = sum(self._penalties.get(enemyID, 0) for enemyID in defeated)
        return node[3] + self._cost_cache[defeated]

    def lower_cost(self,node):
        return self.cost(node)+self.distance.get(node[0],float('inf'))+1

    def upper_score(self,node):
        excess = max(0,self.lower_cost(node)-self.s.baseline_cost)
        if excess >= self.s.zero_score_excess: return 0
        return max(0,self.s.base_points+self.total_reward-self.s.deduction_rate*excess)

    def rank(self,node):
        cost = self.cost(node)
        excess = max(0,cost-self.s.baseline_cost)
        collected = node[1]
        if collected not in self._reward_cache:
            self._reward_cache[collected] = sum(self._rewards.get(artifactID, 0) for artifactID in collected)
        reward = self._reward_cache[collected]
        score = 0 if cost < self.s.baseline_cost or excess >= self.s.zero_score_excess else max(0,self.s.base_points+reward-self.s.deduction_rate*excess)
        return score,-cost,-node[3],reward

    def successors(self,node,collect):
        pos, acquired, defeated, turn = node
        if turn+1 >= self.horizon: return
        live = [(i,e,(e.position.row,e.position.column)) for i,e in enumerate(self.enemies) if e.enemy_id not in defeated]
        occupied = {p for _,_,p in live} | self._patrol_positions(turn)
        future = self._patrol_positions(turn+1)
        for action,q in self.graph[pos]:
            if action in self.allowed and q not in occupied and q not in future:
                yield WorldAction(action),(q,acquired,defeated,turn+1),1
        if pos in future: return
        if Action.ENGAGE in self.allowed:
            for i,e,p in live:
                if abs(pos[0]-p[0])+abs(pos[1]-p[1])==1:
                    yield WorldAction(Action.ENGAGE,target_id=e.enemy_id),(pos,acquired,defeated | {e.enemy_id},turn+1),1+e.encounter_penalty
        if collect and Action.COLLECT in self.allowed:
            for i,a in enumerate(self.artifacts):
                if a.artifact_id not in acquired and pos==(a.position.row,a.position.column):
                    yield WorldAction(Action.COLLECT,target_id=a.artifact_id),(pos,acquired | {a.artifact_id},defeated,turn+1),1
        if Action.WAIT in self.allowed and self.patrols:
            yield WorldAction.wait(),(pos,acquired,defeated,turn+1),1

