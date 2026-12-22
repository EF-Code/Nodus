# phase() from EF-Code/non-deterministic-levin-search snapshot_segments.py,
# v2 scheduler, unchanged. https://doi.org/10.5281/zenodo.25516620
def phase(sim, budget, slots):
    """One phase on an opaque simulator. No observation of unvisited nodes."""
    if budget < 1 or slots < 0:
        raise ValueError('expected positive budget and nonnegative slots')

    def visit(level, entry_inverse):
        # Enumerate maximal admitted routes by incrementing the consumed
        # prefix. Its width can change on the next descent.
        prefix = width = 0
        while True:
            sim.restart(level)
            inverse = entry_inverse
            length = used = 0
            tape = prefix
            while True:
                if sim.accepted():
                    return True
                arity = sim.arity()
                if not arity:
                    break
                child_inverse = arity*inverse
                if (length+1)*child_inverse > budget:
                    if level < slots and child_inverse <= budget:
                        sim.save(level)
                        found = visit(level+1, inverse)
                        sim.drop(level)
                        if found:
                            return True
                    break
                direction = 0
                if arity == 2:
                    if used >= width:
                        tape <<= 1
                        width += 1
                    used += 1
                    direction = (tape >> (width-used)) & 1
                sim.step(direction)
                length += 1
                inverse = child_inverse
            # Strip trailing ones and flip the last zero. The suffix
            # after that decision will be discovered on the next route.
            while width and tape & 1:
                tape >>= 1
                width -= 1
            if not width:
                return False
            prefix = tape+1

    return visit(0, 1)


