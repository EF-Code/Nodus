"""Fixed-depth schedules for the three-block ND03 streaming machine."""


def block_budget(layout, chunk):
    """Maximum segment work for cuts just after the first two blocks."""
    cuts = layout.cuts()
    if len(cuts) != 4:
        raise ValueError('aligned replay requires three blocks')
    work = []
    for i, (a, b) in enumerate(zip(cuts, cuts[1:])):
        # Two choices, one transform, at least one feed, then finalization.
        steps = 3 + max(1, (b-a+chunk-1)//chunk) + int(i == 2)
        work.append(4**(i+1)*steps)
    return max(work)


def aligned(sim, move=False):
    """Execute the same 64 candidates in order, without a transform bank.

    The first child keeps using the active state. On the last child we
    can transfer ownership instead of cloning if no later restore is due.
    """
    def visit(i):
        for m in range(4):
            if i == 0:
                sim.restart(0)
            elif m:
                if move and m == 3:
                    sim.state = sim.saved[i-1]
                    sim.drop(i-1)
                else:
                    sim.restart(i)
                    if m == 3:
                        sim.drop(i-1)
            sim.step(m >> 1)
            sim.step(m & 1)
            while sim.state.block == i:
                sim.step(0)
            if i == 2:
                sim.step(0)
            else:
                sim.save(i)
                visit(i+1)
    visit(0)
    assert all(state is None for state in sim.saved)
