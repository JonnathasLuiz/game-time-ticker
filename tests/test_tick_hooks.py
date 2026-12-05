import pytest

from typing import List

from timeticker.protocols import (
    StateDelta,
    TickHook,
    CompositeTickHook,
    TurnCompositeTickHook,
    SlicedTurnTickHook,
)


# =====================================================================
# Helpers / Dublês de Teste (Spies)
# =====================================================================

class SyncSpyHook:
    def __init__(self, name: str = "sync") -> None:
        self.name = name
        self.calls: List[tuple[int, float]] = []

    def __call__(self, tick: int, dt: float, deltas: List[StateDelta]) -> None:
        self.calls.append((tick, dt))
        deltas.append(
            StateDelta(
                category="test",
                entity_id=self.name,
                changes={"tick": tick},
            )
        )


class AsyncSpyHook:
    def __init__(self, name: str = "async") -> None:
        self.name = name
        self.calls: List[tuple[int, float]] = []

    async def __call__(self, tick: int, dt: float, deltas: List[StateDelta]) -> None:
        self.calls.append((tick, dt))
        deltas.append(
            StateDelta(
                category="test_async",
                entity_id=self.name,
                changes={"tick": tick},
            )
        )


# =====================================================================
# Testes: StateDelta
# =====================================================================

class TestStateDelta:
    def test_to_dict_minimal(self) -> None:
        delta = StateDelta(
            category="economy",
            entity_id="acc_1",
            changes={"balance": 500},
        )
        assert delta.to_dict() == {
            "category": "economy",
            "entity_id": "acc_1",
            "changes": {"balance": 500},
        }

    def test_to_dict_with_coordinates_and_broadcast(self) -> None:
        delta = StateDelta(
            category="building",
            entity_id="prov_1",
            changes={"owner": "player_1"},
            x=10,
            y=25,
            global_broadcast=True,
        )
        assert delta.to_dict() == {
            "category": "building",
            "entity_id": "prov_1",
            "changes": {"owner": "player_1"},
            "x": 10,
            "y": 25,
            "global_broadcast": True,
        }

    def test_to_dict_omits_partial_coordinates(self) -> None:
        delta = StateDelta(
            category="unit",
            entity_id="w_1",
            changes={"hp": 100},
            x=10,
            y=None,
        )
        result = delta.to_dict()
        assert "x" not in result
        assert "y" not in result


# =====================================================================
# Testes: CompositeTickHook
# =====================================================================

class TestCompositeTickHook:
    def test_implements_tick_hook_protocol(self) -> None:
        composite = CompositeTickHook()
        assert isinstance(composite, TickHook)

    @pytest.mark.asyncio
    async def test_executes_sync_and_async_hooks_in_order(self) -> None:
        sync_h = SyncSpyHook("h1")
        async_h = AsyncSpyHook("h2")
        composite = CompositeTickHook([sync_h, async_h])
        deltas: List[StateDelta] = []

        await composite(tick=1, dt=0.05, deltas=deltas)

        assert sync_h.calls == [(1, 0.05)]
        assert async_h.calls == [(1, 0.05)]
        assert [d.entity_id for d in deltas] == ["h1", "h2"]

    @pytest.mark.asyncio
    async def test_add_and_remove_hook(self) -> None:
        h1 = SyncSpyHook("h1")
        h2 = SyncSpyHook("h2")
        composite = CompositeTickHook()
        composite.add_hook(h1)
        composite.add_hook(h2)
        composite.remove_hook(h1)

        deltas: List[StateDelta] = []
        await composite(tick=5, dt=0.1, deltas=deltas)

        assert h1.calls == []
        assert h2.calls == [(5, 0.1)]
        assert len(deltas) == 1


# =====================================================================
# Testes: TurnCompositeTickHook
# =====================================================================

class TestTurnCompositeTickHook:
    def test_invalid_ticks_per_turn_raises(self) -> None:
        with pytest.raises(ValueError):
            TurnCompositeTickHook(ticks_per_turn=0)

        with pytest.raises(ValueError):
            TurnCompositeTickHook(ticks_per_turn=-10)

    @pytest.mark.asyncio
    async def test_executes_only_on_turn_multiples(self) -> None:
        spy = SyncSpyHook("turn_worker")
        turn_hook = TurnCompositeTickHook(hooks=[spy], ticks_per_turn=3, turn=0)
        deltas: List[StateDelta] = []

        for tick in range(7):  # ticks 0, 1, 2, 3, 4, 5, 6
            await turn_hook(tick=tick, dt=0.1, deltas=deltas)

        # Deve executar nos ticks 0, 3 e 6 (3 turnos completos)
        assert [c[0] for c in spy.calls] == [0, 3, 6]
        assert turn_hook.turn == 3
        assert len(deltas) == 3


# =====================================================================
# Testes: SlicedTurnTickHook
# =====================================================================

class TestSlicedTurnTickHook:
    def test_invalid_slices_raises(self) -> None:
        with pytest.raises(ValueError):
            SlicedTurnTickHook(slices=0)

    def test_add_sliced_hook_out_of_bounds_raises(self) -> None:
        sliced = SlicedTurnTickHook(ticks_per_slice=10, slices=3)
        spy = SyncSpyHook()

        with pytest.raises(ValueError):
            sliced.add_sliced_hook(spy, slice_index=-1)

        with pytest.raises(ValueError):
            sliced.add_sliced_hook(spy, slice_index=3)

    @pytest.mark.asyncio
    async def test_executes_all_slices_sequentially_without_starvation(self) -> None:
        """
        Garante que cada slice seja executado na sua vez a cada `ticks_per_slice`,
        e que o turno só incremente após o último slice rodar.
        """
        sliced = SlicedTurnTickHook(ticks_per_slice=2, slices=3, current_turn=0)
        s0 = SyncSpyHook("slice_0_hook")
        s1 = AsyncSpyHook("slice_1_hook")
        s2 = SyncSpyHook("slice_2_hook")
        global_hook = SyncSpyHook("end_of_turn_global")

        sliced.add_sliced_hook(s0, slice_index=0)
        sliced.add_sliced_hook(s1, slice_index=1)
        sliced.add_sliced_hook(s2, slice_index=2)
        sliced.add_hook(global_hook)

        deltas: List[StateDelta] = []

        # Simula 6 ticks (0 a 5):
        # tick 0 -> executa slice 0 (current_slice -> 1, turn = 0)
        # tick 1 -> nada
        # tick 2 -> executa slice 1 (current_slice -> 2, turn = 0)
        # tick 3 -> nada
        # tick 4 -> executa slice 2 + global_hook (current_slice -> 0, turn = 1)
        # tick 5 -> nada
        for tick in range(6):
            await sliced(tick=tick, dt=0.05, deltas=deltas)

        assert [c[0] for c in s0.calls] == [0]
        assert [c[0] for c in s1.calls] == [2]
        assert [c[0] for c in s2.calls] == [4]
        assert [c[0] for c in global_hook.calls] == [4]
        assert sliced.current_slice == 0
        assert sliced.turn == 1

    @pytest.mark.asyncio
    async def test_remove_hook_removes_from_all_slices_and_global(self) -> None:
        sliced = SlicedTurnTickHook(ticks_per_slice=1, slices=2)
        shared_hook = SyncSpyHook("shared")

        sliced.add_hook(shared_hook)
        sliced.add_sliced_hook(shared_hook, slice_index=0)
        sliced.add_sliced_hook(shared_hook, slice_index=1)

        sliced.remove_hook(shared_hook)

        deltas: List[StateDelta] = []
        await sliced(tick=0, dt=0.1, deltas=deltas)
        await sliced(tick=1, dt=0.1, deltas=deltas)

        assert shared_hook.calls == []
        assert deltas == []

    @pytest.mark.asyncio
    async def test_nested_sliced_hooks_and_attach_to_subslice(self) -> None:
        """
        Testa composição hierárquica (sub-slices) e busca recursiva por nome
        sem sobrescrever classes globais ou gerar recursão infinita.
        """
        root = SlicedTurnTickHook(name="world", ticks_per_slice=1, slices=2, slice_name="region")
        sub = SlicedTurnTickHook(name="economy_sub", ticks_per_slice=1, slices=2, slice_name="sector")

        # Anexa o sub-scheduler dentro da region_0 do root
        root.add_sliced_hook(sub, slice_index=0)

        tax_hook = SyncSpyHook("tax_collector")
        attached_count = root.attach_to_subslice("sector_1", tax_hook)

        assert attached_count == 1
        # Garante que os tipos globais não foram corrompidos
        assert isinstance(TurnCompositeTickHook, type)

        deltas: List[StateDelta] = []
        # tick 0: root executa region_0 -> sub executa sector_0 (tax_hook não roda ainda)
        await root(tick=0, dt=0.1, deltas=deltas)
        assert tax_hook.calls == []

        # tick 1: root executa region_1
        await root(tick=1, dt=0.1, deltas=deltas)
        assert tax_hook.calls == []

        # tick 2: root executa region_0 -> sub executa sector_1 (tax_hook roda agora!)
        await root(tick=2, dt=0.1, deltas=deltas)
        assert tax_hook.calls == [(2, 0.1)]
