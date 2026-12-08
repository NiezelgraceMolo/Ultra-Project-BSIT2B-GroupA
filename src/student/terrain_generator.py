"""TODO: generate canonical terrain deterministically from specification and seed."""
from src.api import Terrain, TerrainGenerationSpec, TerrainTopology
from random import Random

# A single grid position stored as row, column.
Cell = tuple[int, int]

# The four cardinal directions: up, down, left, and right.
DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))


class TerrainGenerator:
    """Keep state local; identical inputs must also agree across fresh instances."""

    def __init__(self) -> None:
        # No instance state is stored here because every call to generate_terrain()
        # passes its own specification and seed. Keeping the generator stateless
        # ensures two separate TerrainGenerator instances produce identical results.
        pass

    def generate_terrain(self, specification: TerrainGenerationSpec, seed: int) -> Terrain:
        # Create a fresh Random instance from the seed so randomness is repeatable
        # and does not depend on or affect global random state elsewhere.
        rng = Random(seed)

        # Unpack the requested grid dimensions, topology shape, open-tile bounds,
        # and retry cap so the helper methods can work with clear local values.
        rows, columns = specification.rows, specification.columns
        topology = specification.topology
        minimum, maximum = specification.min_open_tiles, specification.max_open_tiles
        maxAttempts = specification.max_attempts

        # Generate a valid set of open coordinates first, then render that set
        # into the final immutable Terrain grid of walls ('#') and floors ('.').
        openCells = self._generate_candidate(rows, columns, minimum, maximum, topology, maxAttempts, rng)
        return self._build_terrain(rows, columns, openCells)

    def _generate_candidate(self, rows, columns, minimum, maximum, topology, maxAttempts, rng):
        # Some topologies use random sampling or bounded backtracking, which can
        # hit dead ends or miss constraints on a given try. Loop up to maxAttempts
        # times until we get a valid set of open cells.
        for _ in range(maxAttempts):
            # Route to the helper responsible for building the requested shape.
            if topology is TerrainTopology.STRAIGHT_PATH:
                openCells = self._straight_path(rows, columns, minimum, maximum, rng)
            elif topology is TerrainTopology.BENT_PATH:
                openCells = self._bent_path(rows, columns, minimum, maximum, rng)
            elif topology is TerrainTopology.BRANCHING_TREE:
                openCells = self._branching_tree(rows, columns, minimum, maximum, rng)
            elif topology is TerrainTopology.GENERAL:
                openCells = self._general(rows, columns, minimum, maximum, rng)
            else:
                # Fail fast if an unknown or unsupported topology enum is passed.
                raise ValueError("Terrain topology can't be supported.")

            # A None return means that attempt ran out of search steps or failed
            # to satisfy shape rules (such as needing a turn in _bent_path).
            if openCells is None:
                continue

            # Double-check that the final open tile count stays inside [minimum, maximum].
            if not minimum <= len(openCells) <= maximum:
                continue

            # Double-check that every coordinate lies strictly inside the grid bounds.
            if not all(
                0 <= row < rows and 0 <= column < columns
                for row, column in openCells
            ):
                continue

            # Accept the first candidate that passes all bounds and shape checks.
            return openCells

        # If every allowed attempt failed to produce a valid candidate, report an error.
        raise ValueError(f"Unable to generate terrain after {maxAttempts} attempts.")

    @staticmethod
    def _build_terrain(rows, columns, openCells) -> Terrain:
        # Start with every tile blocked as a wall ('#').
        grid = [["#"] * columns for _ in range(rows)]

        # Carve out walkable floor tiles ('.') at each chosen coordinate.
        for row, column in openCells:
            grid[row][column] = "."

        # Join each row into a string and wrap all rows in a tuple for Terrain.
        return Terrain(tuple("".join(row) for row in grid))

    @staticmethod
    def _straight_path(rows, columns, minimum, maximum, rng) -> set[Cell]:
        # A straight path needs at least 2 tiles to form a segment and cannot be
        # longer than the widest side of the grid (rows or columns).
        minimumOpen = max(minimum, 2)
        maximumOpen = min(maximum, max(rows, columns))

        # If the allowed range is inverted, no valid straight path can exist.
        if minimumOpen > maximumOpen:
            raise ValueError("Minimum open tiles exceed grid capacity.")

        # Pick a random path length within the allowed range (inclusive).
        openCell = rng.randint(minimumOpen, maximumOpen)

        # Collect only the orientations where the chosen length actually fits.
        orientation = []
        if columns >= openCell:
            orientation.append("Horizontal")
        if rows >= openCell:
            orientation.append("Vertical")

        # Randomly choose one of the valid orientations for this path.
        final_orientation = rng.choice(orientation)

        # For a horizontal path, pick any row, then pick a starting column far
        # enough left that `openCell` consecutive columns fit without leaving the grid.
        if final_orientation == "Horizontal":
            row = rng.randrange(rows)
            start = rng.randrange(columns - openCell + 1)
            return {(row, column) for column in range(start, start + openCell)}

        # For a vertical path, pick any column, then pick a starting row high
        # enough up that `openCell` consecutive rows fit without leaving the grid.
        column = rng.randrange(columns)
        start = rng.randrange(rows - openCell + 1)
        return {(row, column) for row in range(start, start + openCell)}

    @classmethod
    def _bent_path(cls, rows, columns, minimum, maximum, rng) -> set[Cell] | None:
        # A bent path needs at least 3 tiles (for example, 2 tiles in one direction
        # plus 1 tile turning into another) and leaves at least 1 wall tile.
        minOpenTiles = max(minimum, 3)
        maxOpenTiles = min(maximum, rows * columns - 1)

        # A 1D grid (1 row or 1 column) cannot make a right-angle bend, and an
        # invalid min/max range cannot be satisfied.
        if rows < 2 or columns < 2 or minOpenTiles > maxOpenTiles:
            raise ValueError("Invalid bent path specification.")

        # Choose the target path length and a random starting cell.
        openCell = rng.randint(minOpenTiles, maxOpenTiles)
        start = (rng.randrange(rows), rng.randrange(columns))
        cells = {start}

        # Grow a non-branching, loop-free path from `start` until it reaches
        # `openCell` tiles and includes at least one direction change (`hasTurn`).
        # Pass a step budget so hard configurations stop cleanly instead of looping too long.
        return cls._grow_path(
            cells, start, openCell, rows, columns, rng,
            previousDirection=None, hasTurn=False, budget=[max(256, 16 * openCell)]
        )

    @classmethod
    def _grow_path(cls, cells, current, openCell, rows, columns, rng, previousDirection, hasTurn, budget) -> set[Cell] | None:
        # Decrement the remaining search budget and stop if exhausted.
        if budget[0] <= 0:
            return None
        budget[0] -= 1

        # Once we reach the desired length, accept only if at least one bend occurred.
        if len(cells) == openCell:
            return cells if hasTurn else None

        # Shuffle neighbors so different seeds explore different paths.
        neighbors = cls._get_neighbors(current, rows, columns)
        rng.shuffle(neighbors)

        for candidate in neighbors:
            # Do not revisit tiles already in the path.
            if candidate in cells:
                continue

            # Requiring exactly 1 already-open neighbor around `candidate` ensures
            # `candidate` only connects to `current`—preventing cycles and branches
            # so the result stays a single simple path.
            candidateNeighbors = cls._get_neighbors(candidate, rows, columns)
            openNeighborCount = sum(n in cells for n in candidateNeighbors)
            if openNeighborCount != 1:
                continue

            # Compute the step vector and record whether the direction changed
            # compared to the previous step.
            currentDirection = (candidate[0] - current[0],
                                candidate[1] - current[1])
            newHasTurn = hasTurn or (
                previousDirection is not None
                and currentDirection != previousDirection
            )

            # Try extending the path through `candidate`; if that branch cannot
            # finish within the constraints, remove `candidate` and try another neighbor.
            cells.add(candidate)
            result = cls._grow_path(
                cells, candidate, openCell, rows, columns, rng,
                currentDirection, newHasTurn, budget
            )
            if result is not None:
                return result
            cells.remove(candidate)

        # No neighbor from `current` led to a valid bent path of the target size.
        return None

    @classmethod
    def _branching_tree(cls, rows, columns, minimum, maximum, rng) -> set[Cell] | None:
        # A branching tree requires at least 4 open tiles: 1 center cell plus
        # 3 initial branch neighbors, and at most every cell in the grid.
        minOpenTiles = max(minimum, 4)
        maxOpenTiles = min(maximum, rows * columns)

        if minOpenTiles > maxOpenTiles:
            raise ValueError("Insufficient grid dimensions.")

        # Find all cells that have at least 3 neighbors so they can support
        # three initial branches from a single hub.
        centers = cls._find_centers(rows, columns, rng)
        if not centers:
            raise ValueError("No valid branching center exists.")

        # Pick a target size, choose a center hub, seed 3 branches, and
        # recursively grow the remaining open tiles into a tree without cycles.
        openCell = rng.randint(minOpenTiles, maxOpenTiles)
        centerCell = rng.choice(centers)
        initialBranch = cls._initialize_branches(centerCell, rows, columns, rng)

        return cls._grow_tree(initialBranch, openCell, rows, columns, rng, [max(256, 16 * openCell)])

    @classmethod
    def _find_centers(cls, rows, columns, rng) -> list[Cell]:
        # Scan every grid coordinate and keep those with 3 or more valid neighbors
        # (interior cells have 4; edge cells have 3; corner cells only have 2).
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
        # Start the tree with the chosen center cell plus 3 randomly sampled
        # neighbors so a clear branch structure exists right from the start.
        neighbors = cls._get_neighbors(center, rows, columns)
        initialBranch = {center}
        initialBranch.update(rng.sample(neighbors, 3))
        return initialBranch

    @classmethod
    def _find_frontier(cls, initialBranch: set[Cell], rows, columns, rng) -> list[Cell]:
        # Count how many open tree cells are adjacent to each closed neighbor.
        neighborCounts = {}
        for cell in initialBranch:
            for neighbor in cls._get_neighbors(cell, rows, columns):
                if neighbor not in initialBranch:
                    neighborCounts[neighbor] = neighborCounts.get(neighbor, 0) + 1

        # Only closed cells touching *one* open cell are allowed on the frontier.
        # Touching 2 or more open cells would create a loop (cycle), which would
        # violate the tree topology.
        frontier = [cell for cell, count in neighborCounts.items() if count == 1]

        # Sort coordinates into a deterministic order before shuffling with `rng`
        # so set iteration order never causes inconsistent results across runs.
        frontier.sort()
        rng.shuffle(frontier)
        return frontier

    @classmethod
    def _grow_tree(cls, initialBranch, openCell, rows, columns, rng, budget) -> set[Cell] | None:
        # Stop if we exceed the allowed search budget.
        if budget[0] <= 0:
            return None
        budget[0] -= 1

        # Base case: we have built a connected, cycle-free tree of the exact size needed.
        if len(initialBranch) == openCell:
            return initialBranch

        # Compute valid expansion candidates and try each one via backtracking.
        frontier = cls._find_frontier(initialBranch, rows, columns, rng)
        for candidate in frontier:
            # Add the candidate cell to test if it leads to a valid full tree.
            initialBranch.add(candidate)
            result = cls._grow_tree(initialBranch, openCell, rows, columns, rng, budget)
            if result is not None:
                return result

            # Backtrack: undo the addition if this path could not reach `openCell`.
            initialBranch.remove(candidate)

        return None

    @classmethod
    def _get_neighbors(cls, centerCell, rows, columns) -> list[Cell]:
        # Step in each of the four cardinal directions from `centerCell` and keep
        # only neighbors that stay within [0, rows) and [0, columns).
        neighbors = []
        row, column = centerCell

        for dr, dc in DIRECTIONS:
            newRow = row + dr
            newColumn = column + dc
            if 0 <= newRow < rows and 0 <= newColumn < columns:
                neighbors.append((newRow, newColumn))

        return neighbors

    @classmethod
    def _general(cls, rows, columns, minimum, maximum, rng) -> set[Cell]:
        # Clamp the requested open-tile bounds to valid counts for this grid (0 up to
        # all cells in the grid). Unlike the path/tree topologies, cycles are allowed.
        minOpenTiles = max(minimum, 0)
        maxOpenTiles = min(maximum, rows * columns)

        if minOpenTiles > maxOpenTiles:
            raise ValueError("Invalid number of open tiles.")

        # Choose how many open tiles to generate for this connected region.
        openCells = rng.randint(minOpenTiles, maxOpenTiles)

        # `cells` tracks confirmed open tiles; `frontier` holds candidate closed tiles
        # available to expand into; `frontierSet` mirrors `frontier` for fast O(1)
        # membership checks so we do not add duplicate candidates.
        cells = set()
        frontier = []
        frontierSet = set()

        # Zero open tiles means an all-wall grid, so no growth is needed.
        if openCells == 0:
            return cells

        # Pick a random starting tile and treat it as the initial open region.
        start = (rng.randrange(rows), rng.randrange(columns))
        cells.add(start)
        current = start

        # Repeatedly add unseen neighbors of the newly opened tile to the frontier,
        # then pick a random frontier tile to open next until `openCells` is reached.
        while len(cells) < openCells:
            for neighbor in cls._get_neighbors(current, rows, columns):
                if neighbor not in cells and neighbor not in frontierSet:
                    frontier.append(neighbor)
                    frontierSet.add(neighbor)

            # Swap the randomly chosen candidate to the end of `frontier` and pop it
            # so removal runs in O(1) time instead of shifting later elements.
            index = rng.randrange(len(frontier))
            frontier[index], frontier[-1] = frontier[-1], frontier[index]
            current = frontier.pop()

            # Move the selected tile from the candidate frontier into `cells`.
            frontierSet.remove(current)
            cells.add(current)

        return cells