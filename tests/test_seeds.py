"""A run's seed (shared/seeds.py), and the server's runs following from it."""

from ok_doomer.server.config import ServerConfig
from ok_doomer.server.game import GameServer
from ok_doomer.shared.player import PlayerInput
from ok_doomer.shared.protocol import PROTOCOL_VERSION, Hello, Input, Welcome
from ok_doomer.shared.seeds import SEEDS, new_seed, next_seed, stream, world_seed
from ok_doomer.shared.sim import RIDE_SECONDS


def test_a_streams_numbers_never_change() -> None:
    # Written down, so that "run 41327" is the same on every machine and
    # Python: if these change, every seed anyone's noted is another run.
    assert [stream(41327, "1", "rooms").randrange(1000) for _ in range(2)] == [298, 298]
    assert next_seed(41327) == 2052


def test_each_use_and_floor_has_numbers_of_its_own() -> None:
    names = [(41327, "1", "rooms"), (41327, "2", "rooms"), (41327, "1", "ammo"), (7, "1", "rooms")]
    assert len({stream(*n).random() for n in names}) == len(names)


def test_a_new_seed_is_five_digits_at_most() -> None:
    assert all(0 <= new_seed() < SEEDS for _ in range(50))
    assert len({new_seed() for _ in range(50)}) > 1


def _up_the_lift(seed: int, wait: int) -> GameServer:
    """A server on run `seed`, taken up to floor 1 after `wait` ticks."""
    server = GameServer(ServerConfig(), seed)
    welcome = server.join(Hello(PROTOCOL_VERSION, "ann"))
    assert isinstance(welcome, Welcome)
    for seq in range(1, wait + 2):
        if seq == wait + 1:
            server.world.rng.random()  # (as playing the floor would)
            server.world.ride = RIDE_SECONDS - server.world.config.dt / 2
        server.receive(welcome.player_id, Input(seq, PlayerInput()))
        server.tick()
    assert server.world.map.storey == "1"
    return server


def test_a_floors_chances_come_from_the_run_not_how_the_last_was_played() -> None:
    quick, slow, other = _up_the_lift(5, 1), _up_the_lift(5, 9), _up_the_lift(6, 1)
    first = quick.world.rng.random()
    assert first == slow.world.rng.random() != other.world.rng.random()


def test_the_next_run_has_another_seed_which_plays_the_same_from_the_start() -> None:
    server = GameServer(ServerConfig(), 5)
    server._new_run({})
    assert server.run_seed == next_seed(5) != 5
    again = GameServer(ServerConfig(), server.run_seed)
    assert again.world.rng.random() == server.world.rng.random()
    assert world_seed(5, "1") != world_seed(5, "2")
