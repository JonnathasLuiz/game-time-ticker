from dataclasses import dataclass
from tkinter import N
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
        return data

@runtime_checkable
class TickHook(Protocol):
    """
    Hook executado pelo `TickEngine` em cada passo de simulação (`step_once`).

    Pode ser uma função/método síncrono ou assíncrono (`async def`) ou um objeto
    callable que implementa `__call__(tick, dt, deltas)`. Novos `StateDelta`s devem
    ser anexados diretamente à lista `deltas`.
    """

    def __call__(
        self,
        tick: int,
        dt: float,
        deltas: List[StateDelta],
    ) -> Any:
        """Avança a simulação por `dt` segundos no `tick` atual e registra deltas."""
        ...

class CompositeTickHook(TickHook):
    """
    Agrega múltiplos `TickHook`s (síncronos ou assíncronos) em uma única execução
    ordenada por tick.
    """
    
    def __init__(self, hooks: Optional[List[TickHook]] = None) -> None:
        self._hooks: List[TickHook] = list(hooks or [])

    def add_hook(self, hook: TickHook) -> None:
        """Adiciona um hook ao pipeline de ticks."""
        self._hooks.append(hook)

    def remove_hook(self, hook: TickHook) -> None:
        """Remove uma instância de hook registrada."""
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
    Agrega múltiplos `TickHook`s (síncronos ou assíncronos) em uma única execução
    ordenada por tick.
    """

    def __init__(self, hooks: Optional[List[TickHook]] = None, name: str = "turn", ticks_per_turn: int = 60, turn: int = 0 ) -> None:
        super().__init__(hooks)
        self._ticks_per_turn = ticks_per_turn
        self._turn = turn
        self._name = name

    async def __call__(
        self,
        tick: int,
        dt: float,
        deltas: List[StateDelta],
    ) -> None:

        if tick % self._ticks_per_turn == 0:
            await super().__call__(tick, dt, deltas)
            self._turn = self._turn + 1



class SlicedTurnTickHook(TurnCompositeTickHook):
    """
    Agrega múltiplos `TickHook`s (síncronos ou assíncronos) em uma única execução ordenada por tick, com suporte a turnos.
    """ 

    def __init__(self, hooks: Optional[List[TickHook]] = None,  name: str = "turn", ticks_per_slice: int = 600, slices: int = 10, slice_name: str = "slice", current_turn:int = 0) -> None:
        super().__init__(hooks, name, ticks_per_slice, slices)

        self._hook_list: List[TurnCompositeTickHook] = []
        self._current_slice = current_slice = 0
        self._name = name

        for i in range(slices):
            self._hook_list.append(TurnCompositeTickHook())

    def add_sliced_hook(self, hook: TickHook, slice_index: int = 0) -> None:

        """Adiciona um hook ao pipeline de ticks, em um slice específico."""
        if slice_index < 0 or slice_index >= len(self._hook_list):
            raise ValueError(f"slice_index deve estar entre 0 e {len(self._hook_list) - 1}")
        self._hook_list[slice_index].add_hook(hook)   

    def remove_hook(self, hook: TickHook) -> None:
        super().remove_hook(hook) 

        for slice_hook in self._hook_list:
            slice_hook.remove_hook(hook)

    def add_sub_slice(self, onSubSlice:  str ="slice", slice: List[TurnCompositeTickHook] = []) -> None:
        
    
        finded_subslice = TurnCompositeTickHook =  self.find_subslice(onSubSlice, slice)

        if finded_subslice is not None and len(finded_subslice) > 0:

            for subslice in finded_subslice:

                subslice.add_sliced_hook(self, self._current_slice)

        return None
    
    def find_subslice(self, slice_key: str = "subslice", slice: List[SlicedTurnTickHook] = []) -> Optional[List[SlicedTurnTickHook]]: 
        
        hooks = TurnCompositeTickHook = []

        for hook in self._hook_list:
            
            if hook._name == slice_key:
                hooks.append(hook)

            elif isinstance(hook, SlicedTurnTickHook) and len(hook._hook_list) != 0: 
                hooks.append(hook.find_subslice(slice_key, slice))

        return hooks

    async def __call__(
        self,
        tick: int,
        dt: float,
        deltas: List[StateDelta],
    ) -> None:
        

        hook = self._hook_list[self._current_slice]
        await hook(tick, dt, deltas)

        self._current_slice = self._current_slice + 1 

        if self._current_slice >= len(self._hook_list):
            self._current_slice = 0
            self._turn = self._turn + 1


    
        

        
