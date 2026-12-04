from abc import ABCMeta, ABC, abstractmethod
from dataclasses import dataclass
from enum import Enum
from typing import ClassVar, Self, cast, Any
from collections.abc import Callable, Sequence

from .Serializable import Serializable, Serializer, SerializationContext
from ..EndianedBinaryIO import EndianedReaderIOBase, EndianedWriterIOBase


@dataclass(frozen=True)
class TypeNode[T](Serializer[T], metaclass=ABCMeta): ...


@dataclass(frozen=True)
class ValueNode[T: object](ABC):
    """
    Node that provides some form of value.
    """

    @abstractmethod
    def get_value(self, context: SerializationContext) -> T: ...


@dataclass(frozen=True)
class StaticValueNode[T: object](ValueNode[T]):
    """
    Returns a fixed value.
    """

    value: T

    def get_value(self, context: SerializationContext) -> T:
        return self.value


@dataclass(frozen=True)
class MemberValueNode[T: object](ValueNode[T]):
    """
    Returns the value of the member with the given name.
    """

    member_name: str

    def _get_member_value(self, context: dict[str, object] | object) -> T:
        value: T | None = (
            context.get(self.member_name, None)
            if isinstance(context, dict)
            else getattr(context, self.member_name, None)
        )
        assert value is not None, f"Member {self.member_name} did not exist"

        return value

    def get_value(self, context: SerializationContext) -> T:
        return self._get_member_value(context.state)


@dataclass(frozen=True)
class LengthNode(TypeNode[int]):
    """
    Node that returns the length of a given array.
    """

    value: ValueNode[int]

    def read_from(self, reader, context) -> int:
        return self.value.get_value(context)

    def write_to(self, value: int, writer, context) -> int:
        expected = self.value.get_value(context)

        assert expected == value, f"Expected {expected} value, got {value} value"
        return 0


@dataclass(init=False, frozen=True)
class PrimitiveNode[T](TypeNode[T]):
    """Primitive types are directly parsable and mapped to C types.

    U8, U16, U32, U64
    I8, I16, I32, I64
    F16, F32, F64
    """

    size: ClassVar[int]

    def __new__(cls, *args, **kwargs) -> Self:
        if cls in PRIMITIVE_INSTANCE_MAP:
            return cast(Self, PRIMITIVE_INSTANCE_MAP[cls])

        instance = super().__new__(cls, *args, **kwargs)
        PRIMITIVE_INSTANCE_MAP[cls] = instance
        return instance

    def __repr__(self):
        return f"{self.__class__.__name__}"


type PrimitiveInstanceMapType[T] = dict[type[PrimitiveNode[T]], PrimitiveNode[T]]
PRIMITIVE_INSTANCE_MAP: PrimitiveInstanceMapType = {}


class U8Node(PrimitiveNode[int]):
    size = 1

    def read_from(self, reader, context) -> int:
        return reader.read_u8()

    def write_to(self, value, writer, context) -> int:
        return writer.write_u8(value)


class U16Node(PrimitiveNode[int]):
    size = 2

    def read_from(self, reader, context) -> int:
        return reader.read_u16()

    def write_to(self, value, writer, context) -> int:
        return writer.write_u16(value)


class U32Node(PrimitiveNode[int]):
    size = 4

    def read_from(self, reader, context) -> int:
        return reader.read_u32()

    def write_to(self, value, writer, context) -> int:
        return writer.write_u32(value)


class U64Node(PrimitiveNode[int]):
    size = 8

    def read_from(self, reader, context) -> int:
        return reader.read_u64()

    def write_to(self, value, writer, context) -> int:
        return writer.write_u64(value)


class I8Node(PrimitiveNode[int]):
    size = 1

    def read_from(self, reader, context) -> int:
        return reader.read_i8()

    def write_to(self, value, writer, context) -> int:
        return writer.write_i8(value)


class I16Node(PrimitiveNode[int]):
    size = 2

    def read_from(self, reader, context) -> int:
        return reader.read_i16()

    def write_to(self, value, writer, context) -> int:
        return writer.write_i16(value)


class I32Node(PrimitiveNode[int]):
    size = 4

    def read_from(self, reader, context) -> int:
        return reader.read_i32()

    def write_to(self, value, writer, context) -> int:
        return writer.write_i32(value)


class I64Node(PrimitiveNode[int]):
    size = 8

    def read_from(self, reader, context):
        return reader.read_i64()

    def write_to(self, value, writer, context) -> int:
        return writer.write_i64(value)


class F16Node(PrimitiveNode[float]):
    size = 2

    def read_from(self, reader, context):
        return reader.read_f16()

    def write_to(self, value, writer, context) -> int:
        return writer.write_f16(value)


class F32Node(PrimitiveNode[float]):
    size = 4

    def read_from(self, reader, context):
        return reader.read_f32()

    def write_to(self, value, writer, context) -> int:
        return writer.write_f32(value)


class F64Node(PrimitiveNode[float]):
    size = 8

    def read_from(self, reader, context):
        return reader.read_f64()

    def write_to(self, value, writer, context) -> int:
        return writer.write_f64(value)


@dataclass(frozen=True)
class StringNode(TypeNode[str]):
    """StringNode is either a length-prefixed string or a C-style string.

    If type_info is None, it is a C-style string.
    If type_info is a TypeNode, it is a length-prefixed string with the given type as the length encoding.
    """

    size_node: TypeNode[int] | None = None
    encoding: str = "utf-8"
    errors: str = "surrogateescape"

    def read_from(self, reader, context) -> str:
        if self.size_node is None:
            # C-style string
            return reader.read_cstring()
        else:
            # Length-prefixed string
            length = self.size_node.read_from(reader, context)
            return reader.read(length).decode(self.encoding, self.errors)

    def write_to(self, value, writer, context) -> int:
        if self.size_node is None:
            # C-style string
            return writer.write_cstring(value)
        else:
            # Length-prefixed string
            encoded_value = value.encode(self.encoding, self.errors)
            total_size = self.size_node.write_to(len(encoded_value), writer, context)
            total_size += writer.write(encoded_value)
            return total_size


@dataclass(frozen=True)
class BytesNode(TypeNode[bytes]):
    """BytesNode is a length-prefixed bytes object.

    The first element of type_info is the length encoding type.
    """

    size_node: TypeNode[int]

    def read_from(self, reader, context) -> bytes:
        length = self.size_node.read_from(reader, context)
        return reader.read(length)

    def write_to(self, value: bytes, writer, context) -> int:
        total_size = self.size_node.write_to(len(value), writer, context)
        total_size += writer.write(value)
        return total_size


@dataclass(frozen=True)
class ListNode[T](TypeNode[list[T]]):
    """ListNode relates to a list of parsable nodes of the same type as type_info encoded with a variable length encoding.

    The first element of type_info is the length encoding type.
    The second element of type_info is the type of the list elements.
    """

    elem_node: TypeNode[T]
    size_node: TypeNode[int]

    def read_from(self, reader, context) -> list[T]:
        # TODO: change context to be read list fields?
        length = self.size_node.read_from(reader, context)
        return [self.elem_node.read_from(reader, context) for _ in range(length)]

    def write_to(self, value: Sequence[T], writer, context) -> int:
        total_size = self.size_node.write_to(len(value), writer, context)
        total_size += sum(
            self.elem_node.write_to(element, writer, context) for element in value
        )
        return total_size


@dataclass(frozen=True)
class TupleNode[T](TypeNode[tuple[T, ...]]):
    """TupleNode relates to a tuple of parsable nodes of different types."""

    nodes: tuple[TypeNode[T], ...]

    def read_from(self, reader, context) -> tuple[T, ...]:
        # TODO: change context to be read tuple fields?
        return tuple(node.read_from(reader, context) for node in self.nodes)

    def write_to(self, value: tuple[T, ...], writer, context) -> int:
        return sum(
            node.write_to(val, writer, context) for node, val in zip(self.nodes, value)
        )


@dataclass(frozen=True)
class ClassNodeMember:
    """Represents information about a member of a given ClassNode."""

    name: str
    node: TypeNode
    metadata: dict[str, Any]


@dataclass(frozen=True)
class ClassNode[T](TypeNode[T]):
    """ClassNode relates to a class of parsable nodes of different types."""

    members: tuple[ClassNodeMember, ...]
    call: Callable[[dict[str, object]], T]

    def _read_member(
        self,
        member: ClassNodeMember,
        reader: EndianedReaderIOBase,
        context: SerializationContext,
    ) -> object:
        member_read_context = context.fork(metadata=member.metadata)
        return member.node.read_from(reader, member_read_context)

    def _write_member(
        self,
        value: T,
        member: ClassNodeMember,
        writer: EndianedWriterIOBase,
        context: SerializationContext,
    ) -> int:
        member_write_context = context.fork(metadata=member.metadata)
        return member.node.write_to(
            getattr(value, member.name), writer, member_write_context
        )

    def read_from(self, reader, context) -> T:
        read_context = context.fork(state={})
        for member in self.members:
            read_context.state[member.name] = self._read_member(
                member, reader, read_context
            )

        return self.call(read_context.state)

    def write_to(self, value: T, writer, context) -> int:
        write_context = context.fork(state=value)
        return sum(
            self._write_member(value, member, writer, write_context)
            for member in self.members
        )


@dataclass(frozen=True)
class StructNode[T: Serializable](TypeNode[T]):
    """StructNode relates to a struct of parsable nodes of different types."""

    clz: type[T]

    def read_from(self, reader, context) -> T:
        return self.clz.read_from(reader, context)

    def write_to(self, value: T, writer, context) -> int:
        assert isinstance(value, self.clz), f"Expected {self.clz}, got {type(value)}"
        return self.clz.write_to(value, writer, context)


@dataclass(frozen=True)
class EnumNode[TEnum: Enum, TValue: Serializable](TypeNode[TEnum]):
    """EnumNode relates to an enum of a serializable type."""

    clz: type[TEnum]
    value_node: TypeNode[TValue]

    def read_from(self, reader, context) -> TEnum:
        return self.clz(self.value_node.read_from(reader, context))

    def write_to(self, value: TEnum, writer, context) -> int:
        return self.value_node.write_to(value.value, writer, context)


@dataclass(frozen=True)
class ConvertNode[TRaw: Serializable, TValue: object](TypeNode[TValue]):
    """ConvertNode parses a value of type TRaw and converts it to TValue using the from_raw function.
    For writing, it converts the value to TRaw using the to_raw function.
    """

    raw_node: TypeNode[TRaw]
    from_raw: Callable[[TRaw], TValue]
    to_raw: Callable[[TValue], TRaw]

    def read_from(self, reader, context) -> TValue:
        raw = self.raw_node.read_from(reader, context)
        return self.from_raw(raw)

    def write_to(self, value: TValue, writer, context) -> int:
        raw = self.to_raw(value)
        return self.raw_node.write_to(raw, writer, context)


class VarIntNode(TypeNode[int]):
    def read_from(self, reader, context) -> int:
        return reader.read_varint()

    def write_to(self, value, writer, context) -> int:
        return writer.write_varint(value)


class SVarIntNode(TypeNode[int]):
    def read_from(self, reader, context) -> int:
        return reader.read_signed_varint()

    def write_to(self, value, writer, context) -> int:
        return writer.write_signed_varint(value)


__all__ = (
    "TypeNode",
    "PrimitiveNode",
    "StringNode",
    "ListNode",
    "TupleNode",
    "ClassNode",
    "StructNode",
    "BytesNode",
    "U8Node",
    "U16Node",
    "U32Node",
    "U64Node",
    "I8Node",
    "I16Node",
    "I32Node",
    "I64Node",
    "F16Node",
    "F32Node",
    "F64Node",
    "EnumNode",
    "ConvertNode",
    "StaticValueNode",
    "MemberValueNode",
    "LengthNode",
    "VarIntNode",
    "SVarIntNode",
    "ClassNodeMember",
    "ValueNode",
)
