from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Protocol, runtime_checkable
import inspect


@dataclass
class StateDelta:
    """Delta discreto produzido pela simulação ou por eventos do domínio."""
    category: str
    entity_id: str
    changes: Dict[str, Any]
    x: Optional[int] = None
    y: Optional[int] = None
    global_broadcast: bool = False

    def to_dict(self) -> Dict[str, Any]:
        data: Dict[str, Any] = {
            "category": self.category,
            "entity_id": self.entity_id,
            "changes": self.changes,
        }
        if self.x is not None and self.y is not None:
            data["x"] = self.x
            data["y"] = self.y
        if self.global_broadcast:
            data["global_broadcast"] = self.global_broadcast
        return data


@runtime_checkable
class TickHook(Protocol):
    """
    Hook executado pelo `TickEngine` em cada passo de simulação (`step_once`).
    """
    def __call__(
        self,
        tick: int,
        dt: float,
        deltas: List[StateDelta],
    ) -> Any:
        ...


class CompositeTickHook(TickHook):
    """
    Agrega múltiplos `TickHook`s (síncronos ou assíncronos) em uma única execução
    ordenada por tick.
    """
    def __init__(self, hooks: Optional[List[TickHook]] = None, name: str = "composite") -> None:
        self._hooks: List[TickHook] = list(hooks or [])
        self._name = name

    @property
    def name(self) -> str:
        return self._name

    def add_hook(self, hook: TickHook) -> None:
        self._hooks.append(hook)

    def remove_hook(self, hook: TickHook) -> None:
        self._hooks = [h for h in self._hooks if h is not hook]

    async def __call__(
        self,
        tick: int,
        dt: float,
        deltas: List[StateDelta],
    ) -> None:
        for hook in list(self._hooks):
            result = hook(tick, dt, deltas)
            if inspect.isawaitable(result):
                await result


class TurnCompositeTickHook(CompositeTickHook):
    """
    Executa seus hooks apenas quando o `tick` é múltiplo de `ticks_per_turn`.
    """
    def __init__(
        self,
        hooks: Optional[List[TickHook]] = None,
        name: str = "turn",
        ticks_per_turn: int = 60,
        turn: int = 0,
    ) -> None:
        super().__init__(hooks, name=name)
        if ticks_per_turn <= 0:
            raise ValueError("ticks_per_turn deve ser maior que 0")
        self._ticks_per_turn = ticks_per_turn
        self._turn = turn

    @property
    def turn(self) -> int:
        return self._turn

    async def __call__(
        self,
        tick: int,
        dt: float,
        deltas: List[StateDelta],
    ) -> None:
        if tick % self._ticks_per_turn == 0:
            await super().__call__(tick, dt, deltas)
            self._turn += 1


class SlicedTurnTickHook(TurnCompositeTickHook):
    """
    Divide a execução de um turno em `slices` fatias.
    A cada `ticks_per_slice` ticks, executa uma fatia. Ao completar todas as fatias,
    incrementa o contador de turnos e executa eventuais hooks globais do turno.
    """
    def __init__(
        self,
        hooks: Optional[List[TickHook]] = None,
        name: str = "sliced_turn",
        ticks_per_slice: int = 600,
        slices: int = 10,
        slice_name: str = "slice",
        current_turn: int = 0,
    ) -> None:
        if slices <= 0:
            raise ValueError("slices deve ser maior que 0")
        super().__init__(
            hooks=hooks,
            name=name,
            ticks_per_turn=ticks_per_slice,
            turn=current_turn,
        )
        self._current_slice: int = 0
        # Cada slice é um CompositeTickHook simples (o controle de frequência já é feito pelo pai)
        self._hook_list: List[CompositeTickHook] = [
            CompositeTickHook(name=f"{slice_name}_{i}") for i in range(slices)
        ]

    @property
    def current_slice(self) -> int:
        return self._current_slice

    def add_sliced_hook(self, hook: TickHook, slice_index: int = 0) -> None:
        """Adiciona um hook a um slice específico."""
        if not (0 <= slice_index < len(self._hook_list)):
            raise ValueError(f"slice_index deve estar entre 0 e {len(self._hook_list) - 1}")
        self._hook_list[slice_index].add_hook(hook)

    def remove_hook(self, hook: TickHook) -> None:
        super().remove_hook(hook)
        for slice_hook in self._hook_list:
            slice_hook.remove_hook(hook)

    def find_subslice(self, slice_key: str) -> List[CompositeTickHook]:
        """Busca recursivamente todos os slices ou sub-slices pelo nome."""
        found: List[CompositeTickHook] = []

        for hook in self._hook_list:
            if hook.name == slice_key:
                found.append(hook)

            # Busca dentro dos hooks registrados naquele slice caso algum seja outro SlicedTurnTickHook
            for inner_hook in hook._hooks:
                if isinstance(inner_hook, CompositeTickHook) and inner_hook.name == slice_key:
                    found.append(inner_hook)
                if isinstance(inner_hook, SlicedTurnTickHook):
                    found.extend(inner_hook.find_subslice(slice_key))

        return found

    def attach_to_subslice(self, target_slice_name: str, hook_to_add: TickHook) -> int:
        """Anexa um hook a todos os slices encontrados com `target_slice_name`. Retorna quantos foram anexados."""
        targets = self.find_subslice(target_slice_name)
        for target in targets:
            target.add_hook(hook_to_add)
        return len(targets)

    async def __call__(
        self,
        tick: int,
        dt: float,
        deltas: List[StateDelta],
    ) -> None:
        # Só avança um slice quando atinge o intervalo de ticks_per_slice
        if tick % self._ticks_per_turn != 0:
            return

        active_slice = self._hook_list[self._current_slice]
        await active_slice(tick, dt, deltas)

        self._current_slice += 1

        # Quando todos os slices do ciclo forem executados, fecha o turno
        if self._current_slice >= len(self._hook_list):
            self._current_slice = 0
            # Executa hooks globais registrados diretamente neste SlicedTurnTickHook (se houver)
            await CompositeTickHook.__call__(self, tick, dt, deltas)
            self._turn += 1