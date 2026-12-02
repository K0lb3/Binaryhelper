from abc import ABCMeta
from dataclasses import dataclass, replace
from inspect import isclass
from typing import (
    Annotated,
    Any,
    Protocol,
    Self,
    get_args,
    ClassVar,
    TYPE_CHECKING,
)

from ._typing_helpers import get_origin_type
from .TypeNode import (
    LengthNode,
    StaticValueNode,
    MemberValueNode,
    TypeNode,
    U32Node,
    ClassNode,
    ValueNode,
)


@dataclass(frozen=True)
class ConditionData[T: object]:
    condition: ValueNode[bool]
    default_value: ValueNode[T]


@dataclass(frozen=True)
class BinarySerializableOptions:
    _DEFAULT_LENGTH_TYPE: ClassVar[TypeNode[int]] = U32Node()

    length_type: TypeNode[int] = _DEFAULT_LENGTH_TYPE
    root_node_type: type[ClassNode[object]] = ClassNode
    condition: ConditionData | None = None

    def update(
        self, option: "type[BinarySerializableOption] | BinarySerializableOption"
    ) -> Self:
        if isinstance(option, BinarySerializableOption):
            return option.apply(self)

        arguments = get_args(option)
        origin = get_origin_type(option)

        if origin is Annotated:
            origin = arguments[0]

        assert issubclass(origin, BinarySerializableOption), origin
        return origin.apply_option(self, option)


class BinarySerializableOption(metaclass=ABCMeta):
    def apply[T: BinarySerializableOptions](
        self,
        options: T,
    ) -> T:
        assert False

    @classmethod
    def apply_option[T: BinarySerializableOptions](
        cls,
        options: T,
        option: type[Self],
    ) -> T:
        assert False, (cls, option)


type member[TType] = TType  # TODO: Implement member-only serialization behavior
"""
Used for defining the members to serialize when not all class members should be serialized.
"""
if TYPE_CHECKING:
    custom = Annotated
else:
    type custom[TType, *TOptions] = Annotated
    """
    Used for overriding type-level serialization settings for a given member.
    """


class length_provider(BinarySerializableOption):
    pass


@dataclass(frozen=True)
class prefixed_length[T: int | TypeNode[int]](length_provider):
    """
    Used for specifying the prefixed length type for a variable-length array.
    Must be serializing an int type.
    """

    prefix: type[T]

    @classmethod
    def _parse(cls, val: Any) -> TypeNode[int]:
        annotated_args = get_args(val)
        assert len(annotated_args) == 2, "Annotated type node must have two arguments"
        _annotated_type, annotated_node = annotated_args

        if isclass(annotated_node):
            if issubclass(annotated_node, TypeNode):
                return annotated_node()
            else:
                raise ValueError(
                    f"Length type must be a TypeNode[int] or an instance of it, got {annotated_node} instead."
                )

        if isinstance(annotated_node, TypeNode):
            return annotated_node

        raise RuntimeError(f"Invalid length type: {annotated_node}")

    def apply[TOptions: BinarySerializableOptions](
        self,
        options: TOptions,
    ) -> TOptions:
        node = self._parse(self.prefix)
        return replace(options, length_type=node)

    @classmethod
    def apply_option[TOptions: BinarySerializableOptions](
        cls,
        options: TOptions,
        option: type[Self],
    ) -> TOptions:
        args = get_args(option)
        assert len(args), "prefixed_length must have one argument"
        prefix_type = args[0]
        node = cls._parse(prefix_type)
        return replace(options, length_type=node)


@dataclass(frozen=True)
class static_length(length_provider):
    """
    Used for specifying the size for an constant-sized array.
    """

    length: int

    def apply[T: BinarySerializableOptions](
        self,
        options: T,
    ) -> T:
        return replace(options, length_type=LengthNode(StaticValueNode(self.length)))


@dataclass(frozen=True)
class member_length(length_provider):
    """
    Used for specifying the member that provides the size for a variable-sized array.
    Member must be an int type.
    """

    member_name: str

    def apply[T: BinarySerializableOptions](
        self,
        options: T,
    ) -> T:
        return replace(
            options, length_type=LengthNode(MemberValueNode(self.member_name))
        )


class Converter[TValue, TRaw](Protocol):
    @staticmethod
    def from_raw(raw: TRaw) -> TValue: ...

    @staticmethod
    def to_raw(value: TValue) -> TRaw: ...


type convert[TValue, TRaw, TConverter: Converter] = Annotated[
    TValue, Converter[TValue, TRaw], TConverter
]
"""
Used for directly converting a value to/from a different type when serializing and deserializing.
"""
# pyright complains about Callable | None, but Union seems to be fine????


@dataclass(frozen=True)
class custom_root_node[T: ClassNode](BinarySerializableOption):
    """
    Used for specifying a custom type node to be used as the root instead of the default ClassNode.
    Must return an instance of the type it was initialized with.
    """

    root_node: type[T]

    def apply[TOptions: BinarySerializableOptions](self, options: TOptions) -> TOptions:
        return replace(options, root_node_type=self.root_node)

    @classmethod
    def apply_option[TOptions: BinarySerializableOptions](
        cls,
        options: TOptions,
        option: type[Self],
    ) -> TOptions:
        origin_type = get_origin_type(cls=option)
        assert origin_type is custom_root_node

        args: tuple[type, ...] = get_args(option)
        assert len(args) == 1, "custom_root_node must have exactly one argument"

        return replace(options, root_node_type=args[0])


__all__ = (
    "member",
    "convert",
    "custom",
    "BinarySerializableOptions",
    # length options
    "prefixed_length",
    "static_length",
    "member_length",
    "length_provider",
    # custom root node option
    "custom_root_node",
    "BinarySerializableOption",
    "ConditionData",
)
