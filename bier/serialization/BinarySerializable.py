from dataclasses import replace
from enum import Enum, Flag, IntEnum, IntFlag, StrEnum
from functools import cache
from inspect import isclass
from types import get_original_bases, NoneType, UnionType
from typing import (
    Annotated,
    Any,
    Self,
    get_args,
    get_type_hints,
    ClassVar,
    cast,
    Union,
)

from ._typing_helpers import get_origin_type, resolve_genericalias
from .builtins import (
    cstr,
    f16,
    f32,
    f64,
    i8,
    i16,
    i32,
    i64,
    u8,
    u16,
    u32,
    u64,
)
from .options import (
    BinarySerializableOptions,
    convert,
    custom,
    member,
    BinarySerializableOption,
)
from .metadata import parse_metadata_annotation, is_metadata_annotation
from .Serializable import Serializable, SerializationContext
from .TypeNode import (
    BytesNode,
    ClassNode,
    ConvertNode,
    EnumNode,
    ListNode,
    StringNode,
    StructNode,
    TupleNode,
    TypeNode,
    ClassNodeMember,
)
from .complex import ConditionalNode

PRIMITIVES = (
    u8,
    u16,
    u32,
    u64,
    i8,
    i16,
    i32,
    i64,
    f16,
    f32,
    f64,
)


class BinarySerializable[*TOptions](Serializable):
    @classmethod
    def _get_node(cls) -> ClassNode[Self]:
        return build_type_node(cls)

    @classmethod
    def from_dict(cls, parsed_dict: dict[str, object]) -> Self:
        return cls(**parsed_dict)

    @classmethod
    def read_from(cls, reader, context=None) -> Self:
        return cls._get_node().read_from(reader, context or SerializationContext())

    def write_to(self, writer, context=None) -> int:
        return self._get_node().write_to(
            self, writer, context or SerializationContext()
        )


def get_binary_serializable_spec(
    cls: type[BinarySerializable],
) -> type[BinarySerializable] | None:
    if get_origin_type(cls) is BinarySerializable:
        return cls

    for base in get_original_bases(cls):
        if (spec := get_binary_serializable_spec(base)) is not None:
            return spec

    return None


def parse_enum_base_type(clz: type[Enum]) -> type:
    for enum_spec, value_type in [(StrEnum, str), (IntEnum, int), (IntFlag, int)]:
        if issubclass(clz, enum_spec):
            return value_type

    bases = get_original_bases(clz)
    assert len(bases) == 2, "enum/flag member must have two arguments"
    assert bases[1] is Enum or bases[1] is Flag, (
        "enum/flag second base type must be Enum or Flag"
    )
    return bases[0]


def parse_annotation(
    annotation: Any,
    options: BinarySerializableOptions,
) -> TypeNode:
    if (cond := options.condition) is not None:
        node = parse_annotation(annotation, replace(options, condition=None))
        return ConditionalNode(node, cond.condition, cond.default_value)

    if annotation in PRIMITIVES:
        args = get_args(annotation)
        assert len(args) >= 2 and issubclass(args[1], TypeNode), (
            f"Invalid primitive {annotation}"
        )
        return args[1]()

    origin = get_origin_type(annotation)
    args = get_args(annotation)

    if annotation is cstr:
        return StringNode()

    if annotation is str:
        return StringNode(options.length_type)

    if origin is bytes:
        return BytesNode(options.length_type)

    if origin is list:
        assert len(args) == 1, "list must have one argument"
        elem_node = parse_annotation(
            annotation=args[0],
            options=options,
        )
        return ListNode(elem_node, options.length_type)

    if origin is tuple:
        return TupleNode(
            tuple(parse_annotation(annotation=arg, options=options) for arg in args)
        )

    if origin is custom:
        assert len(args) >= 1, "custom must have at least one argument"
        member_type = args[0]
        member_options = options

        for option in args[1:]:
            if not is_metadata_annotation(option):
                member_options = member_options.update(option)

        return parse_annotation(member_type, member_options)

    if origin is member:
        assert len(args) == 1, "member must have one argument"
        return parse_annotation(args[0], options)

    if origin is convert:
        assert len(args) == 3, "convert must have three arguments"
        value_type, raw_type, converter = args
        raw_node = parse_annotation(raw_type, options)
        return ConvertNode(raw_node, converter.from_raw, converter.to_raw)

    if origin is Annotated:
        for arg in args:
            if isinstance(arg, TypeNode):
                return arg
            elif issubclass(arg, TypeNode):
                return arg()
            elif issubclass(arg, BinarySerializable):
                return StructNode(clz=arg)

    if origin is Union or origin is UnionType:
        # todo: do we want to support other constructs other than T | None?
        # maybe parsing them yes, but not in the default ClassNode parser?
        # could be useful for custom union parsers

        assert len(args) == 2 and (args[0] is NoneType or args[1] is NoneType), (
            "only <T> | None union constructs are currently supported"
        )

        return parse_annotation(
            args[0] if args[0] is not NoneType else args[1],
            options,
        )

    if isclass(annotation):
        if issubclass(annotation, Serializable):
            return StructNode(clz=annotation)

        if issubclass(annotation, Enum):
            value_type = parse_enum_base_type(annotation)
            return EnumNode(annotation, parse_annotation(value_type, options))

    if hasattr(annotation, "__value__"):
        return parse_annotation(
            resolve_genericalias(origin, args),
            options=options,
        )

    raise NotImplementedError(
        f"Unsupported annotation: {annotation}. "
        f"Please use a type from the bier.struct module."
    )


def parse_metadata(
    annotation: Any,
    options: BinarySerializableOptions,
) -> dict[str, object]:
    origin = get_origin_type(annotation)
    args = get_args(annotation)

    if origin is custom:
        metadata = {}
        for option in args[1:]:
            if is_metadata_annotation(option):
                metadata |= parse_metadata_annotation(option)

        return metadata

    if hasattr(annotation, "__value__"):
        return parse_metadata(
            resolve_genericalias(origin, args),
            options=options,
        )

    return {}


def get_serialization_options(
    arguments: tuple[type[BinarySerializableOption] | BinarySerializableOption, ...],
    current_options: BinarySerializableOptions,
) -> BinarySerializableOptions:
    if len(arguments) == 0:
        return current_options

    options = current_options
    for argument in arguments:
        options = options.update(argument)

    return options


def get_type_serialization_options(
    cls: type[BinarySerializable],
) -> BinarySerializableOptions:
    spec = get_binary_serializable_spec(cls)
    if spec is None:
        raise ValueError(f"Type {cls} does not inherit from BinarySerializable")

    arguments = get_args(spec)
    return get_serialization_options(arguments, BinarySerializableOptions())


@cache
def build_type_node[T: BinarySerializable](cls: type[T]) -> ClassNode[T]:
    # get default options from the class
    serialization_options = get_type_serialization_options(cls)

    # get all member type hints
    type_hints = get_type_hints(cls, include_extras=True)

    # filter out class var members
    type_hints = {
        name: value
        for name, value in type_hints.items()
        if get_origin_type(value) is not ClassVar
    }

    members = []
    for name, annotation in type_hints.items():
        node = parse_annotation(annotation, serialization_options)
        metadata = parse_metadata(annotation, serialization_options)
        members.append(ClassNodeMember(name, node, metadata))

    class_node_type = cast(type[ClassNode[T]], serialization_options.root_node_type)

    return class_node_type(
        members=tuple(members),
        call=cls.from_dict,
    )


__all__ = ("BinarySerializable",)
