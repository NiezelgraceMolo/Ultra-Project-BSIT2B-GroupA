"""TODO: generate canonical terrain deterministically from specification and seed."""
from src.api import Terrain, TerrainGenerationSpec, TerrainTopology
from random import Random
"""
why Random and not random, what is the difference?  
"""

Cell = tuple[int, int]
DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))
"""
what is Cell? 
why you decided to use tuple?
what does directions means here when terrain only needs you to provide the geometry?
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
            open_cells = self._straight_path(rows, columns, minimum, maximum, rng)
        elif topology is TerrainTopology.BENT_PATH:
            open_cells = self._bent_path(rows, columns, minimum, maximum, rng)
        elif topology is TerrainTopology.BRANCHING_TREE:
            open_cells = self._branching_tree(rows, columns, minimum, maximum, rng)
        elif topology is TerrainTopology.GENERAL:
            open_cells = self._general(rows, columns, minimum, maximum, rng)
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

        for (row, column) in open_cells:
            grid[row][column] = "."

        terrain_rows = tuple("".join(row) for row in grid)
        return Terrain(terrain_rows)

    """
    Create a random number generator using seed
    Read rows, columns, topology, minimum, and maximums

    IF topology is STRAIGHT_PATH
        open_cells = BUILD_STRAIGHT_PATH(rows, columns, minimum, maximum, rng)

    ELSE IF topology is BENT_PATH
        open_cells = BUILD_BENT_PATH(rows, columns, minimum, maximum, rng)

    ELSE IF topology is BRANCHING_TREE
        open_cells = BUILD_BRANCHING_TREE(rows, columns, minimum, maximum, rng)

    ELSE IF topology is CONNECTED_REGION
        open_cells = BUILD_CONNECTED_REGION(rows, columns, minimum, maximum, rng)

    ELSE
        Raise an unsupported topology error

    Create a grid filled with "#"

    FOR each (row, column) in open_cells
        Set grid[row][column] to "."

    Join the tiles in each row into a string
    Return a Terrain made from the row strings
    """

    @staticmethod
    def _straight_path(rows, columns, minimum, maximum, rng) -> Cell:
        """
        This helper method is required to return a Cell which is a alias type for a set of unique coordinates(row, column) which will served
        as a reference for carving out an open/walkable cell in the terrain.
        """
        
        minimum_open = max(minimum, 2)
        maximum_open = min(maximum, max(rows, columns)) #max(rows, columns) uses the longest dimension. Sa 7 × 8 grid, a horizontal path can have up to 8 tiles or a vertical path can have up to 7 tiles.

        if minimum_open > maximum_open:
            raise ValueError("Minimum open tiles exceed grid capacity.")

        #pick a random open cell inclusively
        open_cell = rng.randint(minimum_open, maximum_open)

        orientation = []
        if columns >= open_cell:
            orientation.append("Horizontal")
        if rows >= open_cell:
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
            start = rng.randrange(columns - open_cell + 1) 
            return {(row, column) for column in range(start, start + open_cell)}
        
        column = rng.randrange(columns)
        start = rng.randrange(rows - open_cell + 1) 
        return{(row, column) for row in range(start, start + open_cell)}

        
    """
    BUILD_STRAIGHT_PATH(rows, columns, minimum, maximum, rng)
        lowest_count = larger of minimum and 2
        highest_count = smaller of maximum and the longest grid dimension

        IF lowest_count > highest_count
            Raise an error because no straight path fits

        Pick a count from lowest_count through highest_count, inclusive

        List the orientations that can fit the count
            Horizontal fits if columns >= count
            Vertical fits if rows >= count

        Randomly choose one fitting orientation
        Randomly choose a starting cell where the entire path fits

        Starting from that cell, add count consecutive cells to a set
            For horizontal, move one column right each step
            For vertical, move one row down each step

        Return the set


        BUILD_BENT_PATH(rows, columns, minimum, maximum, rng)
            IF rows < 2 OR columns < 2
                Raise an error because a bend needs both directions

            lowest_count = larger of minimum and 3
            highest_count = smaller of maximum and (rows + columns - 1)

            IF lowest_count > highest_count
                Raise an error because no bent path fits

            Pick a count from lowest_count through highest_count, inclusive

            List pairs of horizontal and vertical steps where
                Each arm takes at least 1 step
                Horizontal steps <= columns - 1
                Vertical steps <= rows - 1
                1 + horizontal steps + vertical steps = count

            Randomly choose one pair
            Randomly choose the direction of each arm
            Randomly choose a corner where both arms fit

            Add the corner to an open-cell set
            From the corner, add the cells along the horizontal arm
            From the corner, add the cells along the vertical arm

            Return the set

        BUILD_BRANCHING_TREE(rows, columns, minimum, maximum, rng)
            lowest_count = larger of minimum and 4
            highest_count = smaller of maximum and (rows × columns)

            Make a list of possible counts from lowest_count through highest_count
            Shuffle the counts using rng

            List every starting shape made of one junction and three of its neighbors

            FOR each count in the shuffled list
                Try the starting shapes in an order shuffled using rng

                FOR each starting shape
                    result = EXTEND_TREE(starting shape, count, rng)

                    IF result is found
                        Return result

            Raise an error because no branching tree fits


        EXTEND_TREE(open_cells, target_count, rng)
            IF size of open_cells equals target_count
                Return a copy of open_cells

            Find all cells that are inside the grid, still closed,
            and touch exactly one open cell

            Shuffle those candidate cells using rng

            FOR each candidate
                Add it to open_cells
                result = EXTEND_TREE(open_cells, target_count, rng)

                IF result is found
                    Return result

                Remove the candidate from open_cells

            Return failure

        
            
        BUILD_CONNECTED_REGION(rows, columns, minimum, maximum, rng)
            lowest_count = larger of minimum and 1
            highest_count = smaller of maximum and (rows × columns)

            IF lowest_count > highest_count
                Raise an error because no connected region fits

            Pick a count from lowest_count through highest_count, inclusive
            Randomly pick one starting cell

            Put the starting cell in the open-cell set
            Enqueue the starting cell

            WHILE the queue is not empty AND size of open_cells < count
                Dequeue the front cell
                Get its in-bounds neighbors in a fixed order
                Shuffle those neighbors using rng

                FOR each neighbor
                    IF neighbor is not in open_cells
                        Add neighbor to open_cells
                        Enqueue neighbor

                        IF size of open_cells equals count
                            Return open_cells

            Return open_cells
        """
