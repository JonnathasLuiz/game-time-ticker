"""
Testes unitários para o módulo Core (AppContainer, EventDispatcher, TransactionBatchManager, CoreServiceProvider e Domain).
"""

import pytest
from src.core.container import AppContainer, ServiceProvider, ServiceNotFoundError
from src.core.event_bus import EventDispatcher
from src.core.transactions import TransactionBatchManager, TransactionError
from src.core.domain import Entity, ValueObject, AggregateRoot, ExecutionContext
from src.core.service_provider import CoreServiceProvider


class DummyService:
    def __init__(self, value: str = "default") -> None:
        self.value = value


class DummyServiceProvider(ServiceProvider):
    def __init__(self) -> None:
        self.registered = False
        self.booted = False

    def register(self, container: AppContainer) -> None:
        self.registered = True
        container.register_singleton("DummyService", DummyService("provider_value"))

    def boot(self, container: AppContainer) -> None:
        self.booted = True


# --- Testes do AppContainer ---

def test_container_singleton_registration_and_resolution():
    container = AppContainer()
    instance = DummyService("test")
    container.register_singleton("dummy", instance)

    resolved = container.resolve("dummy")
    assert resolved is instance
    assert resolved.value == "test"


def test_container_factory_registration_and_resolution():
    container = AppContainer()
    count = 0

    def dummy_factory(c: AppContainer) -> DummyService:
        nonlocal count
        count += 1
        return DummyService(f"count_{count}")

    container.register_factory("dummy_factory", dummy_factory)

    inst1 = container.resolve("dummy_factory")
    inst2 = container.resolve("dummy_factory")

    assert inst1 is not inst2
    assert inst1.value == "count_1"
    assert inst2.value == "count_2"


def test_container_service_not_found():
    container = AppContainer()
    with pytest.raises(ServiceNotFoundError) as exc_info:
        container.resolve("non_existent")
    assert exc_info.value.key == "non_existent"


def test_container_is_registered():
    container = AppContainer()
    assert not container.is_registered("srv")

    container.register_singleton("srv", DummyService())
    assert container.is_registered("srv")


def test_container_provider_lifecycle():
    container = AppContainer()
    provider = DummyServiceProvider()

    container.register_provider(provider)
    assert provider.registered
    assert not provider.booted
    assert not container.is_booted

    container.boot_providers()
    assert provider.booted
    assert container.is_booted
    assert container.resolve("DummyService").value == "provider_value"


def test_container_late_provider_registration():
    container = AppContainer()
    container.boot_providers()
    assert container.is_booted

    provider = DummyServiceProvider()
    container.register_provider(provider)
    assert provider.registered
    assert provider.booted


# --- Testes do EventDispatcher ---

def test_event_dispatcher_subscribe_and_dispatch():
    dispatcher = EventDispatcher()
    received_payloads = []

    def my_listener(payload):
        received_payloads.append(payload)

    dispatcher.subscribe("user_created", my_listener)
    assert dispatcher.has_listeners("user_created")

    dispatcher.dispatch("user_created", {"user_id": 123})
    assert received_payloads == [{"user_id": 123}]


def test_event_dispatcher_unsubscribe():
    dispatcher = EventDispatcher()
    received = []

    def my_listener(payload):
        received.append(payload)

    dispatcher.subscribe("event", my_listener)
    dispatcher.dispatch("event", 1)
    assert received == [1]

    dispatcher.unsubscribe("event", my_listener)
    assert not dispatcher.has_listeners("event")

    dispatcher.dispatch("event", 2)
    assert received == [1]


# --- Testes do TransactionBatchManager ---

def test_transaction_commit_success():
    manager = TransactionBatchManager()
    state = {"count": 0}

    manager.begin_transaction()
    assert manager.is_in_transaction

    state["count"] += 1
    manager.add_rollback_action(lambda: state.__setitem__("count", state["count"] - 1))

    manager.commit()
    assert not manager.is_in_transaction
    assert state["count"] == 1


def test_transaction_rollback():
    manager = TransactionBatchManager()
    history = []

    manager.begin_transaction()
    history.append("step1")
    manager.add_rollback_action(lambda: history.append("rollback1"))

    history.append("step2")
    manager.add_rollback_action(lambda: history.append("rollback2"))

    manager.rollback()
    assert not manager.is_in_transaction
    # Rollback deve rodar na ordem inversa (LIFO): rollback2 e depois rollback1
    assert history == ["step1", "step2", "rollback2", "rollback1"]


def test_transaction_context_manager_success():
    manager = TransactionBatchManager()
    state = []

    with manager:
        state.append("op1")

    assert state == ["op1"]
    assert not manager.is_in_transaction


def test_transaction_context_manager_rollback_on_exception():
    manager = TransactionBatchManager()
    state = ["initial"]

    with pytest.raises(ValueError):
        with manager:
            state.append("modified")
            manager.add_rollback_action(lambda: state.pop())
            raise ValueError("Something went wrong")

    assert state == ["initial"]
    assert not manager.is_in_transaction


# --- Testes de Domain e CoreServiceProvider ---

def test_core_service_provider_registers_core_services():
    container = AppContainer()
    core_provider = CoreServiceProvider()

    container.register_provider(core_provider)
    container.boot_providers()

    dispatcher = container.resolve("EventDispatcher")
    tx_manager = container.resolve("TransactionBatchManager")

    assert isinstance(dispatcher, EventDispatcher)
    assert isinstance(tx_manager, TransactionBatchManager)


def test_domain_entity_and_value_object():
    class UserEntity(Entity):
        pass

    class AddressVO(ValueObject):
        def __init__(self, street: str, city: str):
            self.street = street
            self.city = city

    e1 = UserEntity("1")
    e2 = UserEntity("1")
    e3 = UserEntity("2")

    assert e1 == e2
    assert e1 != e3

    vo1 = AddressVO("Rua A", "SP")
    vo2 = AddressVO("Rua A", "SP")
    vo3 = AddressVO("Rua B", "SP")

    assert vo1 == vo2
    assert vo1 != vo3


def test_execution_context():
    ctx = ExecutionContext(actor="Player1", jurisdiction_path="Brasil/SP")
    assert ctx.actor == "Player1"
    assert ctx.jurisdiction_path == "Brasil/SP"

    ctx.set_attribute("role", "Governor")
    assert ctx.get_attribute("role") == "Governor"
    assert ctx.get_attribute("non_existent", "default") == "default"
