from bier.serialization.Serializable import SerializationContext
from bier.serialization.TypeNode import (
    ValueNode,
    MemberValueNode,
    StaticValueNode,
    LengthNode,
    TypeNode,
)
from collections.abc import Callable
from dataclasses import dataclass, replace
from .options import (
    length_provider,
    BinarySerializableOptions,
    BinarySerializableOption,
    ConditionData,
)


@dataclass(frozen=True)
class ComputedValueNode[TResult: object, *TSources](ValueNode[TResult]):
    """
    Returns the computed value based on a source value.
    """

    values: tuple[ValueNode, ...]
    computer: Callable[[*TSources], TResult]

    def get_value(self, context: SerializationContext) -> TResult:
        return self.computer(*[x.get_value(context) for x in self.values])


@dataclass(frozen=True)
class computed_length[*T](length_provider):
    sources: tuple[str | int, ...]
    computer: Callable[[*T], int]

    def apply[TOptions: BinarySerializableOptions](
        self,
        options: TOptions,
    ) -> TOptions:
        values: list[ValueNode] = []
        for source in self.sources:
            if isinstance(source, str):
                values.append(MemberValueNode(source))
            else:
                values.append(StaticValueNode(source))

        return replace(
            options,
            length_type=LengthNode(ComputedValueNode(tuple(values), self.computer)),
        )


@dataclass(frozen=True)
class ConditionalNode[T: object](TypeNode[T]):
    node: TypeNode[T]
    conditional: ValueNode[bool]
    default_value: ValueNode[T]

    def read_from(self, reader, context) -> T:
        if self.conditional.get_value(context):
            return self.node.read_from(reader, context)

        return self.default_value.get_value(context)

    def write_to(self, value: T, writer, context) -> int:
        if self.conditional.get_value(context):
            return self.node.write_to(value, writer, context)

        return 0


@dataclass(frozen=True)
class conditional[T: object](BinarySerializableOption):
    condition: ValueNode[bool] | int | str
    default_value: T | None = None

    def _get_value_node(self) -> ValueNode[bool]:
        match self.condition:
            case ValueNode():
                return self.condition
            case int():
                return ComputedValueNode[bool, int](
                    (StaticValueNode(self.condition),), lambda x: x != 0
                )
            case str():
                return ComputedValueNode[bool, int](
                    (MemberValueNode(self.condition),), lambda x: x != 0
                )
            case _:
                assert False

    def apply[TOptions: BinarySerializableOptions](
        self,
        options: TOptions,
    ) -> TOptions:
        node = self._get_value_node()
        return replace(
            options, condition=ConditionData(node, StaticValueNode(self.default_value))
        )


def expression[TResult: object, *TSources](
    expr: Callable[[*TSources], TResult], *arguments: str
) -> ValueNode[TResult]:
    values = tuple(MemberValueNode(x) for x in arguments)
    return ComputedValueNode[TResult, *TSources](values, expr)


__all__ = [
    "ComputedValueNode",
    "ConditionalNode",
    "computed_length",
    "conditional",
    "expression",
]
