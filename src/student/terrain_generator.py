"""TODO: generate canonical terrain deterministically from specification and seed."""
from src.api import Terrain, TerrainGenerationSpec, TerrainTopology
from random import Random

Cell = tuple[int, int]
DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1)) 

# what is Cell? 
# Cell represents one coordinate; a set[Cell] stores unique coordinates.


class TerrainGenerator:
    """Keep state local; identical inputs must also agree across fresh instances."""

    def __init__(self) -> None:
        pass
    """
    Each call to generate_terrain() receives its own specification and seed,
    so there are no instance attributes to initialize. The pass statement
    does nothing. When __init__ finishes, Python implicitly returns None. 
    """

    def generate_terrain(self, specification: TerrainGenerationSpec, seed: int) -> Terrain:
        """
        Generate a terrain based on the provided specification and seed.

        This method determines the required topology, invokes its corresponding
        helper method to obtain the open cell coordinates, and constructs the
        terrain by converting the selected cells into walkable tiles.

        Args:
            specification (TerrainGenerationSpec): Defines the grid dimensions,
                topology, and minimum and maximum number of open tiles.
            seed (int): Controls randomization to ensure reproducible terrain
                generation.

        Returns:
            Terrain: The generated terrain containing walkable tiles ('.')
                and walls ('#').
        """
        # This workbench accepts only its documented public introductory family.
        
        # This workbench accepts only its documented public introductory family.
        
        rng = Random(seed)
       
        rows, columns = specification.rows, specification.columns
        topology = specification.topology
        minimum, maximum = specification.min_open_tiles, specification.max_open_tiles
        maxAttempts = specification.max_attempts
        # These are local variables passed to the topology helpers.
        
        openCells = self._generate_candidate(rows, columns, minimum, maximum, topology, maxAttempts, rng)
        return self._build_terrain(rows, columns, openCells)

    def _generate_candidate(self, rows, columns, minimum, maximum, topology, maxAttempts, rng):
        """Select a topology and manage generation attempts."""
        for _ in range(maxAttempts):
            if topology is TerrainTopology.STRAIGHT_PATH:
                openCells = self._straight_path(rows, columns, minimum, maximum, rng)
            elif topology is TerrainTopology.BENT_PATH:
                openCells = self._bent_path(rows, columns, minimum, maximum, rng)
            elif topology is TerrainTopology.BRANCHING_TREE:
                openCells = self._branching_tree(rows, columns, minimum, maximum, rng)
            elif topology is TerrainTopology.GENERAL:
                openCells = self._general(rows, columns, minimum, maximum, rng)
            else:
                raise ValueError("Terrain topology can't be supported.")
            # we applied the idea of abstraction here where accross diff topologies, they have the same requirements but differ in how they will use those requirements
            # to create their respective geometry.
            # on every helper method, it returns a set of coordinates indicating which cells should be walkable/open cells.

            if openCells is None:
                continue
            
            # Validate the number of open cells.
            if not minimum <= len(openCells) <= maximum:
                continue

            # Validate the coordinates.
            if not all(
                0 <= row < rows and 0 <= column < columns
                for row, column in openCells
            ):
                continue           

            return openCells

        raise ValueError(f"Unable to generate terrain after {maxAttempts} attempts.")


    @staticmethod
    def _build_terrain(rows, columns, openCells) -> Terrain:
        """Convert open coordinates into the canonical terrain."""
        grid = [["#"] * columns for _ in range(rows)]
        for row, column in openCells:
            grid[row][column] = "."
        return Terrain(tuple("".join(row) for row in grid))

    @staticmethod
    def _straight_path(rows, columns, minimum, maximum, rng) -> set[Cell]:
        """
        Generate a continuous straight path within the terrain boundaries.

        Randomly select a valid orientation (horizontal or vertical) and
        a starting position that allows the required number of open cells
        to fit within the grid.

        Returns:
            set[Cell]: A set of unique coordinates representing a straight
                path with no bends, branches, or cycles.

        Raises:
            ValueError: If the required path cannot fit within the grid.
        """
        
        minimumOpen = max(minimum, 2)
        maximumOpen = min(maximum, max(rows, columns)) #max(rows, columns) uses the longest dimension. Sa 7 × 8 grid, a horizontal path can have up to 8 tiles or a vertical path can have up to 7 tiles.

        if minimumOpen > maximumOpen:
            raise ValueError("Minimum open tiles exceed grid capacity.")

        #pick a random open cell inclusively
        openCell = rng.randint(minimumOpen, maximumOpen)

        orientation = []
        if columns >= openCell:
            orientation.append("Horizontal")
        if rows >= openCell:
            orientation.append("Vertical")
        #This append orientations that are possible in the terrain grid.
        

        final_orientation = rng.choice(orientation)
        # for chosen orientation, it picks a random starting column/row index that guarantees all open tiles fit inside the board.

        # Subtracts `open_cell` from `columns`/ 'open_cell' from 'rows' to leave enough room before the edge,
        # and adds 1 because `randrange` excludes the stop value.
        # Return a set of unique coordinate tuples.
        if final_orientation == "Horizontal":
            row = rng.randrange(rows)
            start = rng.randrange(columns - openCell + 1) 
            return {(row, column) for column in range(start, start + openCell)}
        
        column = rng.randrange(columns)
        start = rng.randrange(rows - openCell + 1) 
        return{(row, column) for row in range(start, start + openCell)}

    @classmethod
    def _bent_path(cls, rows, columns, minimum, maximum, rng) -> set[Cell] | None: 
        """
        Generate a simple path containing one or more right-angle bends.

        Extend the endpoint using bounded recursive backtracking.

        Returns:
            set[Cell]: A set of unique coordinates representing an
                path with no branches or cycles.

        Raises:
            ValueError: If no valid bent path fits within the grid.
        """

        #the minimum open tile for a valid bent path is 3 where for each arm, its 2 
        minOpenTiles = max(minimum, 3)
        #the maximum open tiles must not exceed beyond the grid
        maxOpenTiles = min(maximum, rows * columns - 1)

         #validation of the grid dimension
        if rows < 2 or columns < 2 or minOpenTiles > maxOpenTiles:
            raise ValueError("Invalid bent path specification.")

        openCell = rng.randint(minOpenTiles, maxOpenTiles)
        start = (rng.randrange(rows), rng.randrange(columns))
        cells = {start}

        return cls._grow_path(
            cells, start, openCell, rows, columns, rng,
            previousDirection=None, hasTurn=False, budget=[max(256, 16 * openCell)]
        )

    @classmethod
    def _grow_path(cls, cells, current, openCell, rows, columns, rng, previousDirection, hasTurn, budget) -> set[Cell] | None:
        """Expand only the endpoint; backtrack when no valid move remains."""
        if budget[0] <= 0:
            return None
        budget[0] -= 1
        if len(cells) == openCell:
            return cells if hasTurn else None

        neighbors = cls._get_neighbors(current, rows, columns)
        rng.shuffle(neighbors)

        for candidate in neighbors:
            if candidate in cells:
                continue

            candidateNeighbors = cls._get_neighbors(candidate, rows, columns)
            openNeighborCount = sum(n in cells for n in candidateNeighbors)
            if openNeighborCount != 1:
                continue

            currentDirection = (candidate[0] - current[0],
                                candidate[1] - current[1])
            newHasTurn = hasTurn or (
                previousDirection is not None
                and currentDirection != previousDirection
            )
            cells.add(candidate)
            result = cls._grow_path(
                cells, candidate, openCell, rows, columns, rng,
                currentDirection, newHasTurn, budget
            )
            if result is not None:
                return result
            cells.remove(candidate)

        return None

    @classmethod
    def _branching_tree(cls, rows, columns, minimum, maximum, rng) -> set[Cell] | None:
        """
        Generate a connected and acyclic terrain containing branches
        within the maximum number of permitted generation attempts.

        Each attempt selects a target number of open cells, a branching
        center, and an initial branching structure. Recursive backtracking
        is used to expand the structure.

        Returns:
            set[Cell]: A completed branching tree.

        Raises:
            ValueError: If the specification is infeasible or generation
                fails within the maximum number of attempts.
        """

        #the minimum open tile for a valid branching tree must be at least 4
        minOpenTiles = max(minimum, 4)
        #the maximum open tiles must not exceed beyond the grid
        maxOpenTiles = min(maximum, rows * columns)

        if minOpenTiles > maxOpenTiles:
            raise ValueError("Insufficient grid dimensions.")

        centers = cls._find_centers(rows, columns, rng) #this is a list of center candidates for the branching tree

        if not centers:
            raise ValueError("No valid branching center exists.")

        openCell = rng.randint(minOpenTiles, maxOpenTiles)

        centerCell = rng.choice(centers)

        initialBranch = cls._initialize_branches(centerCell, rows, columns, rng)

        result = cls._grow_tree(initialBranch, openCell, rows, columns, rng, [max(256, 16 * openCell)])

        return result

    @classmethod
    def _find_centers(cls, rows, columns, rng) -> list[Cell]:
        """
        Identify valid center cells for establishing a branching tree.

        A cell is considered a valid center if it has at least three
        orthogonally adjacent neighbors within the terrain boundaries.

        Returns:
            A collection of valid center coordinates.
        """
        centers = []

        for row in range(rows):
            for column in range(columns):
                
                cell = (row, column)

                neighbors = cls._get_neighbors(cell, rows, columns)

                if len(neighbors) >= 3:
                    centers.append(cell)

        return centers

    @classmethod
    def _initialize_branches(cls, center, rows, columns, rng) -> set[Cell]:
        """Choose three distinct neighbors to establish a branching vertex."""
        neighbors = cls._get_neighbors(center, rows, columns)
        initialBranch = {center}
        initialBranch.update(rng.sample(neighbors, 3))
        return initialBranch

    @classmethod
    def _find_frontier(cls, initialBranch: set[Cell], rows, columns, rng) -> list[Cell]:
        """Examine only neighbors of open cells, not the entire grid."""
        neighborCounts = {}
        for cell in initialBranch:
            for neighbor in cls._get_neighbors(cell, rows, columns):
                if neighbor not in initialBranch:
                    neighborCounts[neighbor] = neighborCounts.get(neighbor, 0) + 1

        frontier = []
        for cell, count in neighborCounts.items():
            if count == 1:
                frontier.append(cell)

        # Establish a stable order before seeded shuffling.
        frontier.sort()
        rng.shuffle(frontier)
        return frontier

    @classmethod
    def _grow_tree(cls, initialBranch, openCell, rows, columns, rng, budget) -> set[Cell] | None:
        """
        Recursively expand an existing tree until the required number
        of open cells is reached.

        Consider only unoccupied cells with exactly one adjacent open
        cell to preserve connectivity and prevent cycles. Use backtracking
        when a selected cell cannot lead to a valid tree of the required size.

        Returns:
            set[Cell] | None: The completed tree if successful,
                otherwise None.
        """
        
        if budget[0] <= 0:
            return None
        budget[0] -= 1
        #base case
        if len(initialBranch) == openCell:
            return initialBranch

        frontier = cls._find_frontier(initialBranch, rows, columns, rng) #-> list[Cell]

        for candidate in frontier:
            
            #Make a decision
            initialBranch.add(candidate)
            
            #Recursive case -> Every recursive expansion adds one open cell. Once the target is reached, the completed structure is returned.
            result = cls._grow_tree(initialBranch, openCell, rows, columns, rng, budget)
            
            if result is not None:
                return result

            #Bactracking -> This happens if the next step would invalidate the required terrain
            initialBranch.remove(candidate)

        return None
            
    @classmethod
    def _get_neighbors(cls, centerCell, rows, columns) -> list[Cell]:
        """
        Identify the valid orthogonally adjacent neighbors of a cell.

        Examine the four possible directions (up, down, left, and right)
        and include only coordinates within the terrain boundaries.

        Returns:
            A collection of valid neighboring cell coordinates.
        """
        
        neighbors = []

        row, column = centerCell

        for dr, dc in DIRECTIONS:

            newRow = row + dr
            newColumn = column + dc

            if (0 <= newRow < rows and 0 <= newColumn < columns):
                neighbors.append((newRow, newColumn))

        return neighbors

    @classmethod
    def _general(cls, rows, columns, minimum, maximum, rng) -> set[Cell]:
        """
        Generate a connected region of open cells within the terrain.

        Randomly select a starting cell and progressively expand the
        region by adding valid orthogonally adjacent cells until the
        required number of open cells is reached.

        Unlike the other topologies, the region may contain multiple
        branches, bends, and cycles.

        Returns:
            set[Cell]: A set of unique coordinates representing the
                connected region, or an empty set if no cells are required.

        Raises:
            ValueError: If the required connected region cannot be generated.
        """

        minOpenTiles = max(minimum, 0)
        maxOpenTiles = min(maximum, rows * columns)

        if minOpenTiles > maxOpenTiles:
            raise ValueError("Invalid number of open tiles.")

        openCells = rng.randint(minOpenTiles, maxOpenTiles)

        cells = set() #This set contains the coordinates that are officially open.
        frontier = [] #This list contains all potential candidates for the next open cell.
        frontierSet = set() #It contains the same coordinates as frontier, but its purpose is to efficiently check whether a coordinate has already been discovered.

        if openCells == 0: #If no open cells are required, there is no reason to continue generating.
            return cells
    
        start = (rng.randrange(rows), rng.randrange(columns)) #Otherwise, we randomly select a starting coordinate.

        cells.add(start)
        current = start

        while len(cells) < openCells:
            #This loop is responsible for continuously expanding the terrain until the desired number of open cells is reached.
            
            for neighbor in cls._get_neighbors(current, rows, columns):
                if neighbor not in cells and neighbor not in frontierSet:
                    frontier.append(neighbor)
                    frontierSet.add(neighbor)

            index = rng.randrange(len(frontier))
            # Swap with the last candidate to avoid shifting list elements.
            frontier[index], frontier[-1] = frontier[-1], frontier[index]
            current = frontier.pop()

            frontierSet.remove(current)
            cells.add(current)
            #The coordinate is no longer a candidate because it has officially become an open cell.

        return cells

