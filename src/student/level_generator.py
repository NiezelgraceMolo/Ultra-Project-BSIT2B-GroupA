"""Assemble complete levels from the supplied terrain generator."""
from collections import deque
from random import Random
from heapq import heappush, heappop
from src.api import (ArtifactDefinition, CharacterDefinition, EnemyDefinition,
                     GenerationFailure, LevelDefinition, LevelSpecification,
                     Position, TerrainGeneratorContract, TerrainTopology)

Cell = tuple[int, int]
DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))


class LevelGenerator:
    def __init__(self, terrain_generator: TerrainGeneratorContract) -> None:
        self.__terrain_generator = terrain_generator

    @property
    def terrain_generator(self) -> TerrainGeneratorContract:
        return self.__terrain_generator
    
    #MAP
    def generate_level(self, specification: LevelSpecification, seed: int) -> LevelDefinition:
        # Generation state is local to this call.
        rng = Random(seed)
        
        for attempt in range(specification.max_attempts):
            try:
                terrain = self.terrain_generator.generate_terrain(
                    specification.terrain_spec, seed + attempt)
            except (GenerationFailure, ValueError):
                continue
            
            graph = self._graph(terrain.terrain_rows)
            
            if not self._check_structure(graph, specification):
                continue
            
            for start, end in self._endpoint_pairs(graph, specification, rng):
                
                positions = self._select_positions(graph, start, end, specification, rng) #the cell for artifacts/enemies
                
                if positions is None:
                    continue
                
                artifactPositions, enemyPositions = positions
                
                # A shortest route needs distance moves and one EXIT.
                # Check a route accounting for mandatory static encounters.
                if not self._can_complete(graph, start, end, enemyPositions, specification.max_turns):
                    continue
                return self._build_level(specification, seed, terrain, start, end,
                                         artifactPositions, enemyPositions, rng)
        
        raise GenerationFailure("LevelGenerator", "No compliant level candidate was found within the attempt budget.")
    
    #Ang graph is a LIST na aha naka map ang OPEN TILES na pwede agian sa characters. Gigamit sa PATH METHOD kay easy to search.
    @staticmethod
    def _graph(rows):
        """Store each open cell and its orthogonal open neighbors."""
        graph = {}
        
        for row, line in enumerate(rows):
            for column, symbol in enumerate(line):
                if symbol == ".":
                    graph[(row, column)] = []
        
        for row, column in graph:
            for dr, dc in DIRECTIONS:
                neighbor = (row + dr, column + dc)
                if neighbor in graph:
                    graph[(row, column)].append(neighbor)
       
        return graph
    
    #CHECK if acceptable ba ang form sa map, CRITERIA: Tile connection,Route length,turn limit or entity space.
    #structural validity of the terrain
    @staticmethod
    def _check_structure(graph, specification) ->bool:
        branches = 0
        deadEnds = 0

        #requirements
        for neighbors in graph.values():
            if len(neighbors) >= 3:
                branches += 1
            elif len(neighbors) == 1:
                deadEnds += 1
       
        return (len(graph) >= 2 and branches >= specification.min_branch_tiles
                and deadEnds <= specification.max_dead_end_tiles)

    @staticmethod
    def _distances(graph, start, blockedEdge=None):
        """BFS: find SHORTEST DISTANCES and route parents."""
        distances = {start: 0}
        parents = {start: None}
        queue = deque([start])
       
        while queue:
            current = queue.popleft()
            for neighbor in graph[current]:
                if blockedEdge is not None:
                    if (current, neighbor) == blockedEdge or (neighbor, current) == blockedEdge:
                        continue
               
                if neighbor not in distances:
                    distances[neighbor] = distances[current] + 1
                    parents[neighbor] = current
                    queue.append(neighbor)
        
        return distances, parents
    
    #Bali diri mag-provide mga ALTERNATE_PATHS from start padung end, dayun ang controller nadayun ang mamili if aha ang mas better pa na path
    @classmethod
    def _has_alternate_path(cls, graph, start, end, parents, edgeCache):
        """A route edge is avoidable if its endpoints remain connected without it."""
        current = end
       
        while current != start:
            parent = parents[current]
            edge = frozenset((current, parent))
            if edge not in edgeCache:
                distances, _ = cls._distances(graph, current, (current, parent))
                edgeCache[edge] = parent in distances
            if edgeCache[edge]:
                return True
            current = parent
       
        return False
    
    #ENDPOINT PAIRS, mamili or mag determine ang START ug END
    #DEPENDS ON THE TOPOLOGY
    @classmethod
    def _endpoint_pairs(cls, graph, specification, rng):
        """Yield valid pairs on demand instead of storing all possible pairs."""
        topology = specification.terrain_spec.topology
        endpoints = []
        
        for cell, neighbors in graph.items():
            if topology == TerrainTopology.GENERAL or len(neighbors) == 1:
                endpoints.append(cell)
        
        if specification.require_alternate_path and topology != TerrainTopology.GENERAL:
            return
       
        rng.shuffle(endpoints)
        edgeCache = {}
        maximum = min(specification.max_route_moves, specification.max_turns - 1)
       
        for start in endpoints:
            distances, parents = cls._distances(graph, start)
            ends = []
           
            for end in endpoints:
                distance = distances.get(end, 0)
                if distance > 0 and specification.min_route_moves <= distance <= maximum:
                    ends.append(end)
           
            rng.shuffle(ends)
           
            for end in ends:
                if specification.require_alternate_path:
                    if not cls._has_alternate_path(graph, start, end, parents, edgeCache):
                        continue
                yield start, end
   
    #determines the coordinate of ENEMIES and ARTIFACTS
    @staticmethod
    def _select_positions(graph, start, end, specification, rng):
        """Choose enemy positions first, then apply overlap rules to artifacts."""
        cells = []
        
        for cell in graph:
            if specification.allow_entities_on_endpoints or cell not in (start, end):
                cells.append(cell)
        
        enemyCells = []
        
        for cell in cells:
            if cell != start:
                enemyCells.append(cell)
       
        enemyCount = specification.enemy_count
        artifactCount = specification.artifact_count
        
        if specification.allow_entity_overlap:
            if (enemyCount and not enemyCells) or (artifactCount and not cells):
                return None
            enemies = [rng.choice(enemyCells) for _ in range(enemyCount)]
            artifacts = [rng.choice(cells) for _ in range(artifactCount)]
        else:
            if enemyCount > len(enemyCells) or enemyCount + artifactCount > len(cells):
                return None
            enemies = rng.sample(enemyCells, enemyCount)
            occupied = set(enemies)
            artifactCells = []
            for cell in cells:
                if cell not in occupied:
                    artifactCells.append(cell)
            artifacts = rng.sample(artifactCells, artifactCount)
        
        return artifacts, enemies


    #Finishable ba on time? like kaya banimo maka reach sa exit within the MAX_TURNS.
    #If dili siya FInsishable mag move siya to another start and exit na MAP.
    #
    @staticmethod
    def _can_complete(graph, start, end, enemyPositions, maxTurns) -> bool:
        """Dijkstra: each move costs one turn plus engagements at its destination."""
        counts = {}
        for cell in enemyPositions:
            counts[cell] = counts.get(cell, 0) + 1
        distances = {start: 0}
        pending = [(0, start)]
        
        while pending:
            cost, current = heappop(pending)
            if cost != distances[current]:
                continue
           
            if current == end:
                return cost + 1 <= maxTurns
            
            for neighbor in graph[current]:
                newCost = cost + 1 + counts.get(neighbor, 0)
                
                if newCost + 1 <= maxTurns and newCost < distances.get(neighbor, float("inf")):
                    distances[neighbor] = newCost
                    heappush(pending, (newCost, neighbor))
        
        return False

    @staticmethod
    def _create_artifacts(specification, positions, rng):
        artifacts = []
        
        for index, cell in enumerate(positions):
            value = rng.randint(specification.artifact_value_min, specification.artifact_value_max)
            artifacts.append(ArtifactDefinition(f"artifact-{index}", Position(*cell), value))
        
        return tuple(artifacts)

    @staticmethod
    def _create_enemies(specification, positions, rng):
        enemies = []
        
        for index, cell in enumerate(positions):
            penalty = rng.randint(specification.enemy_penalty_min, specification.enemy_penalty_max)
            enemies.append(EnemyDefinition(f"enemy-{index}", Position(*cell), penalty))
        
        return tuple(enemies)
    
    
    # UNDER SA BUILD_LEVEL ANG C_ARTIFACTS ug C_ENEMIES.
    @classmethod
    def _build_level(cls, specification, seed, terrain, start, end, artifactPositions, enemyPositions, rng):
        
        return LevelDefinition(level_id=specification.level_id, profile_id=specification.profile_id,
            seed=seed, terrain=terrain, start=Position(*start), exit=Position(*end),
            character=CharacterDefinition(specification.agent_id),
            artifacts=cls._create_artifacts(specification, artifactPositions, rng),
            enemies=cls._create_enemies(specification, enemyPositions, rng))

