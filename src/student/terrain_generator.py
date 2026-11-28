"""TODO: generate canonical terrain deterministically from specification and seed."""
from src.api import Terrain, TerrainGenerationSpec, TerrainTopology
from random import Random
from itertools import combinations
"""
why Random and not random, what is the difference?  
"""

Cell = tuple[int, int]
DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1)) #
"""
what is Cell? 
-> this is an alias type so that everytime the method declared that it must return a cell, it means it must return a set of unique elements specfically (row, column)
why you decided to use tuple?
 -> Because a tuple stores elements that are only unique.
what does directions means here when terrain only needs you to provide the geometry?
-> 
"""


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
        # This workbench accepts only its documented public introductory family.
        
        rng = Random(seed)
        rows, columns = specification.rows, specification.columns
        topology = specification.topology
        minimum, maximum = specification.min_open_tiles, specification.max_open_tiles
        """
        we store the specifications as a global variable where other functions can read it.
        """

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
        
        """
        we applied the idea of abstraction here where accross diff topologies, they have the same requirements but differ in how they will use those requirements
        to create their respective geometry.
        on every helper method, it returns a set of list of what cells should be walkable/open cells.
        """

        """
        we first creates a terrain which is an all wall then for every unique coordinate/set of (row, column)tuple , we carved those out in the all wall terrain
        we then return a terrain passing the tuple of strings
        """
        grid = [["#"] * columns for _ in range(rows)]

        for (row, column) in openCells:
            grid[row][column] = "."

        terrain_rows = tuple("".join(row) for row in grid)
        return Terrain(terrain_rows)


    @staticmethod
    def _straight_path(rows, columns, minimum, maximum, rng) -> Cell:
        """
        This helper method is required to return a Cell which is a alias type for a set of unique coordinates(row, column) which will served
        as a reference for carving out an open/walkable cell in the terrain.
        """
        
        minimumOpen = max(minimum, 2)
        maximumOpen = min(maximum, max(rows, columns)) #max(rows, columns) uses the longest dimension. Sa 7 × 8 grid, a horizontal path can have up to 8 tiles or a vertical path can have up to 7 tiles.

        if minimumOpen > maximumOpen:
            raise ValueError("Minimum open tiles exceed grid capacity.")

        #pick a random open cell inclusively
        ini = rng.randint(minimumOpen, maximumOpen)

        orientation = []
        if columns >= ini:
            orientation.append("Horizontal")
        if rows >= ini:
            orientation.append("Vertical")
        """
        This append orientations that are possible in the terrain grid.
        """

        final_orientation = rng.choice(orientation)
        """
        for chosen orientation, it picks a random starting column/row index that guarantees all open tiles fit inside the board.

        Subtracts `open_cell` from `columns`/ 'open_cell' from 'rows' to leave enough room before the edge,
        and adds 1 because `randrange` excludes the stop value.
        this will then return a tuple of unique cells.
        """
        if final_orientation == "Horizontal":
            row = rng.randrange(rows)
            start = rng.randrange(columns - ini + 1) 
            return {(row, column) for column in range(start, start + ini)}
        
        column = rng.randrange(columns)
        start = rng.randrange(rows - ini + 1) 
        return{(row, column) for row in range(start, start + ini)}


    @staticmethod
    def _bent_path(rows, columns, minimum, maximum, rng) -> set[Cell]: 

        #validation of the grid dimension
        if rows < 2 or columns < 2:
            raise ValueError("Bent path requires at least 2 rows and 2 columns")

        #the minimum open tile for a valid bent path is 3 where for each arm, its 2 
        minOpenTiles = max(minimum, 3)
        #the maximum open tiles must not exceed beyond the grid
        maxOpenTiles = min(maximum, rows + columns - 1)

        if minOpenTiles > maxOpenTiles:
            raise ValueError("Insufficient grid dimensions.")

        #randomly pick open tile inclusively
        ini = rng.randint(minOpenTiles, maxOpenTiles)

    
        #validating the arm length
        minHorizontalArm = max(2, ini - rows + 1) #
        maxHorizontalArm = min(columns, ini - 1) 
        """
        feasable horizontal length range
        -> horizontal + Vertical - Bend Point = Open Cells
        -> the possible longest horizontal length must basically not exceed the grid
        and the minumum must not be below 2
        ->for the possible longest row length, it also should not exceed the row and its minmum must not be below 0 
        """

        horizontalLength = rng.randint(minHorizontalArm, maxHorizontalArm)
        verticalLength = ini - horizontalLength + 1 

        #randomly selects where the row and column extends, whether upward or downward and left or right.
        rowDirection = rng.choice([-1, 1])
        columnDirection = rng.choice([-1, 1])

        """
        The valid bend point determines where you can place the bend point without either arm extending outside
        the grid.
        """
        #determine valid bend point row range
        if rowDirection == 1: #downward
            minBendRow = 0
            maxBendRow = rows - verticalLength
        else: #upward
            minBendRow = verticalLength - 1
            minBendRow = rows - 1

        #determine valid bend point column range
        if columnDirection == 1: #Right
            minBendColumn = 0
            maxBendColumn = columns - horizontalLength
        else: #left
            minBendColumn = horizontalLength - 1
            maxBendColumn = columns - 1

        #randomly select the bend point coordinates
        bendRow = rng.randint(minBendRow, maxBendRow)
        bendColumn = rng.randint(minBendColumn, maxBendColumn)

        cells = set()

        for cell in range(horizontalLength):
            row = bendRow
            column = bendColumn + columnDirection * cell

            cells.add((row, column))

        for cell in range(1, verticalLength): #it starts at one because the bend point is covered in the horizontal arm
            row = bendRow + rowDirection * cell
            column = bendColumn

            cells.add((row, column))

        return cells


    """
    Branching tree combines grapgh theory, randomized selection, recursion, and backtracking. 
    Is considers every orthogonal adjacency between open cells as an edge.
    """

    @classmethod
    def _branching_tree(cls, rows, columns, minimum, maximum, rng):
        """
        This method coordinate the overall branching tree genreration
        """

        #the minimum open tile for a valid branching tree must be at least 4
        minOpenTiles = max(minimum, 4)
        #the maximum open tiles must not exceed beyond the grid
        maxOpenTiles = min(maximum, rows * columns)

        if minOpenTiles > maxOpenTiles:
            raise ValueError("Insufficient grid dimensions.")

        #randomly pick open tile inclusively
        ini = rng.randint(minOpenTiles, maxOpenTiles)

        centers = cls._find_centers(rows, columns, rng) #this is a list of center candidates for the branching tree

        #this for loop block iterates through the possible branching centers and their possible initial structures
        for centerCell in centers:
            initialStructure = cls._initialize_branches(centerCell, rows, columns, rng)
                #this contructs every possible initial branching initialBranch (3 adjacent cell) for each center candidate
           
            for initialBranch in initialStructure:
                result = cls._grow_tree(initialBranch, ini, rows, columns, rng)
                    #this completes the chosen initial initialBranch of the branching tree

                if result is not None:
                    return result
                    """
                    There are two possible outcomes from '_grow_tree'. A complete set of open_cells is returned or
                    None if there is no valid expansion for the initial initialBranch.
                    """

        raise ValueError("Unable to generate a branching tree.")
        #This value error means that it can't generate a valid terrain through all the four possible initialBranch for each center candidates
   
    @classmethod
    def _find_centers(cls, rows, columns, rng) -> list[Cell]:
        
        centers = []

        for row in range(rows):
            for column in range(columns):
                
                cell = (row, column)

                neighbors = cls._get_neighbors(cell, rows, columns)

                if len(neighbors) >= 3:
                    centers.append(cell)

        rng.shuffle(centers)
        """
        Since we traverse the terrain row by row, the centers are always appended in the same order.
        Also, the for loop block in the '_branching_tree' iterates over the list of center candidates which
        will always attempt (0, 1) first, regardless of the seed. Since the method returns immediately upon 
        successful generation, later centers might never be attempted.

        Basically, this rearranges the elements inside the existing list. It is not necessary however, shuffling allows the seed to influence 
        where the branching tree originates, rather than always prioritizing the upper-left of the terrain.
        """       

        return centers
    
    @classmethod
    def _initialize_branches(cls, center, rows, columns, rng) -> list[set[Cell]]:
        # Constuct all possible initial branching structures for a given center

        neighbors = cls._get_neighbors(center, rows, columns)

        neighborCombinations = list(combinations(neighbors, 3))
            #Initial branch/neighbors only need three. This line generates all possible groups of three neighbors from the available neighboring cells.
        
        structures = []
        for combination in neighborCombinations:

            initialBranch = {center} #creates a set of one possible branching geometry containing the center coordinate
            initialBranch.update(combination) # adds the neighbor combination to the set
            structures.append(initialBranch) # stores the entire set into the collection of possible branching geometries
            """
            These three lines are responsible for constructing one complete initial 
            branching initialBranch and storing it in a list of possible structures.
            """

        rng.shuffle(structures)
        """
        Same logic with shuffling the center of the tree. This one randomizes the order in which possible initial branching geometries of a particular center are attempted.
        Without shuffling, the algorithm would consistently prioritize the first available center and the first available branching geometry.
        """

        return structures

    
    @classmethod
    def _find_frontier(cls, initialBranch: set[Cell], rows, columns, rng) -> list[Cell]:
        """
        This method identifies which closed cells can safely become part of the existing branching
        tree without violating its geometric properties.

        frontier -> a collection of cells that are not yet open but are eligible to become open because they are adjacent to an existing open cell.
        """
        
        frontier = []

        for row in range(rows):
            for column in range(columns):
                #explores all cell in the grid

                cell = (row, column)

                if cell in initialBranch: #cells that are already walkable is skipped
                    continue

                neighbors = cls._get_neighbors(cell, rows, columns) #get the neighbors of the coordinate being examined

                openNeighborCount = 0
                
                for neighbor in neighbors:
                    if neighbor in initialBranch:
                        openNeighborCount += 1
                """
                Determines how many connections tha candidate cell would habe the existing tree if we opened it.
                """
                if openNeighborCount == 1:
                    frontier.append(cell)
                """
                This part right here is the crucial part because it protects the tree's geometric properties.
                In graph theory, every open cell represents a vertex, and every orthogonal adjacency between open cells represents an edge.
                If a cell with 0 or 2 and more connection either is a disconnected or cyclic path
                """
                    
        rng.shuffle(frontier)
            
        return frontier
        
    @classmethod
    def _grow_tree(cls, initialBranch, openCell, rows, columns, rng) -> set[Cell] | None:
        
        """
        This method is responsible for expanding an initial branching structure 
        until it reaches the required number of open cells while maintaining a valid tree geometry.
        """
        
        #base case
        if len(initialBranch) == openCell:
            return initialBranch.copy()

        frontier = cls._find_frontier(initialBranch, rows, columns, rng) #-> list[Cell]

        for candidate in frontier:
            
            #Make a decision
            initialBranch.add(candidate)
            
            #Recursive case -> Every recursive expansion adds one open cell. Once the target is reached, the completed structure is returned.
            result = cls._grow_tree(initialBranch, openCell, rows, columns, rng)
            
            if result is not None:
                return result

            #Bactracking -> This happens if the next step would invalidate the required terrain
            initialBranch.remove(candidate)

        return None
            
    @classmethod
    def _get_neighbors(cls, centerCell, rows, columns) -> list[Cell]:
        """
        This calculates all valid/available orthogonal neighbors of a given coordinate and
        checks whether these neighbors are within the grid.
        """
        
        neighbors = []

        row, column = centerCell

        for dr, dc in DIRECTIONS:

            newRow = row + dr
            newColumn = column + dc

            if (0 <= newRow < rows and 0 <= newColumn < columns):
                neighbors.append((newRow, newColumn))

        return neighbors

    @staticmethod
    def _general(rows, columns, minimum, maximum, rng) -> set[Cell]:
        """
        Returns a set of unique coordinates. It determines which coordinates should become walkable.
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
            """
            This loop is responsible for continuously expanding the terrain until the desired number of open cells is reached.
            """
            row, column = current

            for dr, dc in DIRECTIONS:
                neighbor = (row + dr, column + dc)
                nr, nc = neighbor

                if ( 0 <= nr < rows and 0 <= nc < columns and neighbor not in cells and neighbor not in frontierSet):
                    frontier.append(neighbor)
                    frontierSet.add(neighbor)
                #Prevents exceeding vertical boundaries, Prevents exceeding horizontal boundaries, Prevents reopening an existing open cell, Prevents duplicate frontier candidates

            index = rng.randrange(len(frontier))
            current = frontier.pop(index)
            #randomly selects a frontier cell and retrieve and remove that cell

            frontierSet.remove(current)
            cells.add(current)
            #The coordinate is no longer a candidate because it has officially become an open cell.

        return cells

