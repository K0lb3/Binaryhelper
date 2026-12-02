import sys

if sys.version_info < (3, 12):
    raise ImportError("bier.serialization requires Python 3.12 or higher")
del sys

from .BinarySerializable import (
    BinarySerializable,
)
from .builtin_aliases import (
    bytes_d,
    list_d,
    str_d,
)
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
    varint,
    uvarint,
    svarint,
)
from .options import (
    convert,
    custom,
    member,
    prefixed_length,
    static_length,
    member_length,
    custom_root_node,
)
from .TypeNode import (
    ClassNode,
    ListNode,
    PrimitiveNode,
    StringNode,
    TupleNode,
    TypeNode,
)
from .Serializable import (
    SerializationContext,
)
from .complex import (
    ComputedValueNode,
    ConditionalNode,
    computed_length,
    conditional,
    expression,
)
