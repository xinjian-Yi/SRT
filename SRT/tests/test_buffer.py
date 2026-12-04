from srt.core.buffer import TrajectoryBuffer
from srt.core.types import ToolCall, Trajectory


def mk(i, ok=True, cat='c', tools=('a',)):
    return Trajectory(task_id=f't{i}', task_prompt=f'q{i}', category=cat,
                      trace=[ToolCall(tool=t, args={}) for t in tools],
                      final_answer='x', reward=1.0 if ok else 0.0)


def fill(policy, n=200, size=64):
    b = TrajectoryBuffer(size=size, policy=policy, seed=0)
    for i in range(n):
        b.add(mk(i, ok=i % 3 != 0, cat='c%d' % (i % 4), tools=('a', 'b') if i % 2 else ('c',)))
    return b


def test_size_cap_all_policies():
    for p in ['reservoir', 'fifo', 'stratified', 'kcenter']:
        assert len(fill(p)) <= 64, p


def test_small_history_keeps_everything():
    b = TrajectoryBuffer(size=64)
    for i in range(10):
        b.add(mk(i))
    assert len(b) == 10


def test_fifo_keeps_most_recent():
    b = fill('fifo', n=100, size=10)
    assert [t.task_id for t in b.items] == [f't{i}' for i in range(90, 100)]


def test_reservoir_is_seeded_and_counts_history():
    b1, b2 = fill('reservoir'), fill('reservoir')
    assert [t.task_id for t in b1.items] == [t.task_id for t in b2.items]
    assert b1.seen == 200


def test_success_failure_split():
    b = fill('reservoir')
    assert len(b.successes()) + len(b.failures()) == len(b)
    assert b.failures()


def test_stratified_keeps_failures():
    b = fill('stratified', n=300, size=16)
    assert b.failures() and b.successes()
