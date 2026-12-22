"""Scala code renderer for struct-writer."""

import logging
from pathlib import Path
from typing import Any

from struct_writer.definitions import (
    BitField,
    DefinedType,
    Enumeration,
    Group,
    Structure,
    TypeDefinitions,
)
from struct_writer.templating import Template

_logger = logging.getLogger(__name__)

rendered: set[str] = {"file"}

# Constants for Scala integer limits
INT_MAX_VALUE = 2147483647
INT_MIN_VALUE = -2147483648
UINT32_MAX = 0xFFFFFFFF  # 4294967295
UINT32_OVERFLOW = 0x100000000  # 2^32, for unsigned to signed conversion

# Constants for path parsing
SRC_MAIN_SCALA_PATH = ("src", "main", "scala")
SRC_MAIN_SCALA_LEN = 3

# Constants for byte sizes
BITS_8 = 8
BITS_16 = 16
BITS_32 = 32
BITS_64 = 64
BYTES_1 = 1
BYTES_2 = 2
BYTES_4 = 4

# Scala reserved keywords that need backtick escaping
SCALA_KEYWORDS = {
    "abstract",
    "case",
    "catch",
    "class",
    "def",
    "do",
    "else",
    "extends",
    "false",
    "final",
    "finally",
    "for",
    "forSome",
    "if",
    "implicit",
    "import",
    "lazy",
    "match",
    "new",
    "null",
    "object",
    "override",
    "package",
    "private",
    "protected",
    "return",
    "sealed",
    "super",
    "this",
    "throw",
    "trait",
    "true",
    "try",
    "type",
    "val",
    "var",
    "while",
    "with",
    "yield",
}


def escape_scala_keyword(name: str) -> str:
    """Escape Scala keywords with backticks.

    Used for field names, parameter names, and identifiers that may
    conflict with Scala reserved words.
    """
    return f"`{name}`" if name in SCALA_KEYWORDS else name


def _escaped_member_name(member: dict[str, Any]) -> str:
    """Get the escaped member name for use in generated code."""
    return escape_scala_keyword(member["name"])


def format_large_int(value: int, *, for_pattern_match: bool = False) -> str:
    """Format integer literal for Scala.

    Args:
        value: The integer value to format
        for_pattern_match: If True, format for use in pattern matching against Int.
                          Values >= 0x80000000 are converted to signed Int representation
                          to match correctly when the tag variable is Int type.

    For pattern matching on Int variables:
        - 0x80000000 (2147483648) becomes -2147483648
        - 0x80000001 (2147483649) becomes -2147483647
        - etc.
    """
    if for_pattern_match and value > INT_MAX_VALUE and value <= UINT32_MAX:
        # Convert unsigned 32-bit to signed 32-bit for Int pattern matching
        signed_value = value - UINT32_OVERFLOW
        return str(signed_value)
    if value > INT_MAX_VALUE or value < INT_MIN_VALUE:
        return f"{value}L"
    return str(value)


def render_file(
    definitions: dict[str, Any],
    templates: dict[str, Any],
    output_file: Path,
) -> str:
    """Render complete Scala file from definitions."""
    rendered.clear()
    rendered.add("file")

    parsed_definitions = TypeDefinitions.from_dict(definitions)

    # Extract package from output file path
    package = extract_package_from_path(output_file)

    s = ""
    s += Template(templates["file"]["description"]).safe_render(
        file=parsed_definitions.file_info
    )
    s += Template(templates["file"]["header"]).safe_render(
        out_file=output_file, package=package
    )
    s += render_definitions(parsed_definitions, templates)
    s += Template(templates["file"]["footer"]).safe_render(out_file=output_file)
    return s


def extract_package_from_path(output_file: Path) -> str:
    """Extract Scala package from file path (e.g., com.example.generated)."""
    parts = output_file.parts
    try:
        # Look for scala/src/main/scala pattern
        if "scala" in parts:
            scala_idx = parts.index("scala")
            # Check for src/main/scala pattern after scala
            remaining = parts[scala_idx + 1 :]
            if (
                len(remaining) >= SRC_MAIN_SCALA_LEN
                and remaining[:SRC_MAIN_SCALA_LEN] == SRC_MAIN_SCALA_PATH
            ):
                package_parts = remaining[
                    SRC_MAIN_SCALA_LEN:-1
                ]  # Exclude the filename
                return ".".join(package_parts)
        # Look for just src/main/scala pattern
        if "src" in parts:
            src_idx = parts.index("src")
            remaining = parts[src_idx:]
            if (
                len(remaining) >= SRC_MAIN_SCALA_LEN
                and remaining[:SRC_MAIN_SCALA_LEN] == SRC_MAIN_SCALA_PATH
            ):
                package_parts = remaining[
                    SRC_MAIN_SCALA_LEN:-1
                ]  # Exclude the filename
                return ".".join(package_parts)
    except (ValueError, IndexError):
        pass
    return "generated"


def _build_structure_to_groups(
    definitions: dict[str, DefinedType],
) -> dict[str, list[str]]:
    """Build a mapping of structure_name -> list of group names it belongs to."""
    result: dict[str, list[str]] = {}
    for name, defn in definitions.items():
        if isinstance(defn, Group):
            for member in defn.as_group().members:
                result.setdefault(member.type, []).append(name)
    return result


def render_definitions(
    definitions: TypeDefinitions,
    templates: dict[str, Any],
) -> str:
    """Render all definitions."""
    s = ""
    element_names = sorted(definitions.definitions.keys())

    structure_to_groups = _build_structure_to_groups(definitions.definitions)

    # Render groups first (they define the sealed traits that structures extend)
    group_names = sorted(
        k for k, v in definitions.definitions.items() if isinstance(v, Group)
    )
    for element_name in group_names:
        s += render_definition(
            element_name,
            definitions.definitions,
            templates,
            structure_to_groups,
        )

    # Render remaining definitions
    for element_name in element_names:
        s += render_definition(
            element_name,
            definitions.definitions,
            templates,
            structure_to_groups,
        )
    return s


def render_definition(
    element_name: str,
    definitions: dict[str, DefinedType],
    templates: dict[str, Any],
    structure_to_groups: dict[str, list[str]] | None = None,
) -> str:
    """Render a single definition based on its type."""
    if element_name in rendered:
        return ""
    rendered.add(element_name)
    definition = definitions[element_name]
    s = ""
    if isinstance(definition, Structure):
        s += render_structure(element_name, definitions, templates)
    elif isinstance(definition, Enumeration):
        s += render_enum(element_name, definitions, templates)
    elif isinstance(definition, Group):
        s += render_group(
            element_name, definitions, templates, structure_to_groups
        )
    elif isinstance(definition, BitField):
        s += render_bit_field(element_name, definitions, templates)

    return s


def scala_type_for_member(
    member_type: str,
    size: int,
    definitions: dict[str, DefinedType],
) -> str:
    """Get the Scala type for a structure member.

    For unknown types (not in type_map and not a defined type), returns
    Array[Byte] to match the bytes.slice() decode that is generated.
    """
    # Type mappings for primitive types
    int_types = {BYTES_1: "Byte", BYTES_2: "Short", BYTES_4: "Int", 8: "Long"}
    uint_types = {BYTES_1: "Int", BYTES_2: "Int", BYTES_4: "Long", 8: "Long"}
    type_map = {
        "int": int_types.get(size, "Int"),
        "uint": uint_types.get(size, "Long"),
        "bool": "Boolean" if size == BYTES_1 else "Array[Byte]",
        "bytes": "Array[Byte]",
        "reserved": "Array[Byte]",
        "str": "String",
    }
    if member_type in type_map:
        return type_map[member_type]
    # Return the type if it's a defined type, otherwise Array[Byte] for unknown
    if member_type in definitions:
        return member_type
    return "Array[Byte]"


def decode_call_for_member(
    member: dict[str, Any],
    offset: int,
    definitions: dict[str, DefinedType],
) -> str:
    """Generate the decode call for a structure member."""
    member_type = member["type"]
    size = member["size"]
    end = offset + size

    int_funcs = {
        BYTES_1: "bytesToInt8LE",
        BYTES_2: "bytesToInt16LE",
        BYTES_4: "bytesToInt32LE",
        8: "bytesToInt64LE",
    }
    uint_funcs = {
        BYTES_1: "bytesToUint8LE",
        BYTES_2: "bytesToUint16LE",
        BYTES_4: "bytesToUint32LE",
        8: "bytesToUint64LE",
    }

    if member_type == "int" and size in int_funcs:
        return f"BinaryUtils.{int_funcs[size]}(bytes, {offset})"
    if member_type == "uint" and size in uint_funcs:
        return f"BinaryUtils.{uint_funcs[size]}(bytes, {offset})"
    if member_type == "bool" and size == BYTES_1:
        return f"bytes({offset}) != 0"
    if member_type == "str":
        return f'new String(bytes.slice({offset}, {end}).takeWhile(_ != 0), "UTF-8")'
    if member_type in definitions:
        return f"{member_type}.fromBytes(bytes.slice({offset}, {end}))"
    return f"bytes.slice({offset}, {end})"


def encode_call_for_member(
    member: dict[str, Any],
    definitions: dict[str, DefinedType],
) -> str:
    """Generate the encode call for a structure member."""
    member_type = member["type"]
    member_name = _escaped_member_name(member)
    size = member["size"]

    int_funcs = {
        BYTES_1: "int8LEtoBytes",
        BYTES_2: "int16LEtoBytes",
        BYTES_4: "int32LEtoBytes",
        8: "int64LEtoBytes",
    }
    uint_funcs = {
        BYTES_1: "uint8LEtoBytes",
        BYTES_2: "uint16LEtoBytes",
        BYTES_4: "uint32LEtoBytes",
        8: "uint64LEtoBytes",
    }

    if member_type == "int" and size in int_funcs:
        return f"bytes.appendAll(BinaryUtils.{int_funcs[size]}(event.{member_name}))"
    if member_type == "uint" and size in uint_funcs:
        return f"bytes.appendAll(BinaryUtils.{uint_funcs[size]}(event.{member_name}))"
    if member_type == "bool" and size == BYTES_1:
        return f"bytes.append(if (event.{member_name}) 1.toByte else 0.toByte)"
    if member_type == "str":
        return f'bytes.appendAll(event.{member_name}.getBytes("UTF-8").take({size}).padTo({size}, 0.toByte))'
    if member_type in definitions:
        return f"bytes.appendAll(event.{member_name}.toByteSeq.get)"
    return f"bytes.appendAll(event.{member_name})"


def render_enum(
    element_name: str,
    definitions: dict[str, DefinedType],
    templates: dict[str, Any],  # noqa: ARG001
) -> str:
    """Render a Scala enum as a sealed trait with case objects and jsoniter-scala codec."""
    enumeration = definitions[element_name]
    enum_dict = enumeration.to_dict()

    s = f"""// {enum_dict["display_name"]}
// {enum_dict["description"]}
sealed trait {element_name} extends ByteSequence {{
  override def SizeInBytes: Int = {enum_dict["size"]}
  override def toByteSeq: Try[Seq[Byte]] = Success(Seq({element_name}.toByte(this)))
  def toDisplayString: String = {element_name}.toDisplayString(this)
}}

object {element_name} {{
  // Wrapper for unknown enum values
  final case class UnknownValue(value: Byte) extends {element_name}
"""
    # Generate case objects (escape Scala keywords)
    for value in enum_dict.get("values", []):
        escaped_label = escape_scala_keyword(value["label"])
        s += f"  case object {escaped_label} extends {element_name}\n"

    # Generate fromByte
    s += f"\n  def fromByte(value: Byte): Option[{element_name}] = value match {{\n"
    for value in enum_dict.get("values", []):
        escaped_label = escape_scala_keyword(value["label"])
        s += f"case {value['value']} => Some({element_name}.{escaped_label})\n"
    s += "    case _ => None\n"
    s += "  }\n\n"

    # Generate toByte
    s += f"  def toByte(value: {element_name}): Byte = value match {{\n"
    for value in enum_dict.get("values", []):
        escaped_label = escape_scala_keyword(value["label"])
        s += f"case {element_name}.{escaped_label} => {value['value']}.toByte\n"
    s += "    case UnknownValue(v) => v\n"
    s += "  }\n\n"

    # Generate toDisplayString
    s += f"  def toDisplayString(value: {element_name}): String = value match {{\n"
    for value in enum_dict.get("values", []):
        escaped_label = escape_scala_keyword(value["label"])
        s += f'case {element_name}.{escaped_label} => "{value["label"]}"\n'
    s += f'    case UnknownValue(v) => f"${{v & 0xFF}}%02X (len={enum_dict["size"]})"\n'
    s += "  }\n\n"

    # Generate fromDisplayString
    s += f"  def fromDisplayString(s: String): Option[{element_name}] = {{\n"
    for value in enum_dict.get("values", []):
        escaped_label = escape_scala_keyword(value["label"])
        s += f'    if (s == "{value["label"]}") return Some({element_name}.{escaped_label})\n'
    s += "    None\n"
    s += "  }\n\n"

    # Generate fromBytes
    s += f"  def fromBytes(bytes: Array[Byte]): {element_name} =\n"
    s += "    fromByte(bytes(0)).getOrElse(UnknownValue(bytes(0)))\n\n"

    # Generate jsoniter-scala codec for enum (serializes as display string)
    s += "  // jsoniter-scala codec - serializes enum as display string\n"
    s += f"  implicit val codec: JsonValueCodec[{element_name}] = new JsonValueCodec[{element_name}] {{\n"
    s += f"    override def decodeValue(in: JsonReader, default: {element_name}): {element_name} = {{\n"
    s += "      val s = in.readString(null)\n"
    s += "      fromDisplayString(s).getOrElse(UnknownValue(0))\n"
    s += "    }\n"
    s += f"    override def encodeValue(x: {element_name}, out: JsonWriter): Unit = {{\n"
    s += "      out.writeVal(toDisplayString(x))\n"
    s += "    }\n"
    s += f"    override def nullValue: {element_name} = UnknownValue(0)\n"
    s += "  }\n"
    s += "}\n\n"

    return s


def _render_structure_case_class(
    structure_name: str,
    structure_dict: dict[str, Any],
    definitions: dict[str, DefinedType],
    base_trait: str,
) -> str:
    """Render the case class definition for a structure."""
    s = f"// {structure_dict['display_name']}\n"
    s += f"// {structure_dict['description']}\n"
    s += f"final case class {structure_name}(\n"

    member_lines = []
    for member in structure_dict.get("members", []):
        escaped_name = _escaped_member_name(member)
        if member["type"] == "reserved":
            member_lines.append(f"  {escaped_name}: Array[Byte],")
        else:
            scala_type = scala_type_for_member(
                member["type"], member["size"], definitions
            )
            comment = (
                f" // {member['description']}"
                if member.get("description")
                else ""
            )
            member_lines.append(f"  {escaped_name}: {scala_type},{comment}")

    s += "\n".join(member_lines)
    s += f"\n) extends {base_trait} with JsonSerializable {{\n"
    s += f"  override def SizeInBytes: Int = {structure_name}.SizeInBytes\n"
    s += f"  override def toByteSeq: Try[Seq[Byte]] = {structure_name}.encode(this)\n\n"
    s += "  // JSON serialization using jsoniter-scala\n"
    s += f"  def serialize(): String = writeToString(this)({structure_name}.codec)\n"
    s += f"  def serializeToBytes(): Array[Byte] = writeToArray(this)({structure_name}.codec)\n"
    s += "}\n\n"
    return s


def _render_structure_companion(
    structure_name: str,
    structure_dict: dict[str, Any],
    definitions: dict[str, DefinedType],
) -> str:
    """Render the companion object for a structure."""
    s = f"object {structure_name} extends ByteSequenceCodec[{structure_name}] {{\n\n"
    s += f"  final val SizeInBytes = {structure_dict['size']}\n\n"
    s += "  // jsoniter-scala codec - derived at compile time\n"
    s += f"  implicit val codec: JsonValueCodec[{structure_name}] = JsonCodecMaker.make\n\n"
    s += "  // Binary decode/encode\n"
    s += f"  override def decode(bytes: Array[Byte], streamPositionHead: Long): Try[{structure_name}] = Try {{\n"
    s += "    fromBytes(bytes)\n  }\n\n"
    s += f"  override def encode(event: {structure_name}): Try[Seq[Byte]] = Try {{\n"
    s += "    toBytes(event)\n  }\n\n"

    # Generate fromBytes
    s += f"  def fromBytes(bytes: Array[Byte]): {structure_name} = {{\n"
    s += f"    {structure_name}(\n"
    offset = 0
    for member in structure_dict.get("members", []):
        escaped_name = _escaped_member_name(member)
        decode_expr = decode_call_for_member(member, offset, definitions)
        s += f"      {escaped_name} = {decode_expr},\n"
        offset += member["size"]
    s += "    )\n  }\n\n"

    # Generate toBytes
    s += f"  def toBytes(event: {structure_name}): Seq[Byte] = {{\n"
    s += "    val bytes = mutable.ArrayBuffer.empty[Byte]\n"
    for member in structure_dict.get("members", []):
        s += f"    {encode_call_for_member(member, definitions)}\n"
    s += "    bytes.toSeq\n  }\n\n"

    s += "  // JSON deserialization\n"
    s += f"  def deserialize(json: String): {structure_name} = readFromString(json)(codec)\n"
    s += f"  def deserialize(bytes: Array[Byte]): {structure_name} = readFromArray(bytes)(codec)\n"
    s += "}\n\n"
    return s


def render_structure(
    structure_name: str,
    definitions: dict[str, DefinedType],
    templates: dict[str, Any],
    extends_trait: str | None = None,
) -> str:
    """Render a Scala structure as a case class with codec and jsoniter-scala JSON support."""
    structure = definitions[structure_name].as_structure()
    structure_dict = structure.to_dict()

    # Render any member types first
    s = ""
    for member in structure.members:
        if member.type in definitions and member.type not in rendered:
            s += render_definition(member.type, definitions, templates)

    base_trait = extends_trait or "ByteSequence"
    s += _render_structure_case_class(
        structure_name, structure_dict, definitions, base_trait
    )
    s += _render_structure_companion(
        structure_name, structure_dict, definitions
    )
    return s


def _get_structure_fields(
    type_name: str,
    definitions: dict[str, DefinedType],
) -> dict[str, tuple[str, int]] | None:
    """Get fields from a structure as {name: (type, size)} dict, or None if invalid."""
    if type_name not in definitions:
        return None
    structure = definitions[type_name]
    if not isinstance(structure, Structure):
        return None
    return {m.name: (m.type, m.size) for m in structure.members}


def find_common_fields(
    group: Group,
    definitions: dict[str, DefinedType],
) -> list[tuple[str, str, int]]:
    """Find fields that are common to all members of a group.

    Returns a list of (field_name, field_type, field_size) tuples for fields that:
    1. Exist in ALL member structures
    2. Have the same type AND size in all members

    This allows generating abstract methods in the sealed trait.
    """
    if not group.members:
        return []

    # Get the first member's fields as the baseline
    candidate_fields = _get_structure_fields(group.members[0].type, definitions)
    if candidate_fields is None:
        return []

    # Check all other members - keep only fields that exist with same type AND size
    for group_member in group.members[1:]:
        member_fields = _get_structure_fields(group_member.type, definitions)
        if member_fields is None:
            return []

        # Keep only fields that match in both name and (type, size)
        candidate_fields = {
            name: type_size
            for name, type_size in candidate_fields.items()
            if member_fields.get(name) == type_size
        }

    # Return as list of tuples (name, type, size), sorted by field name
    return sorted(
        [
            (name, type_, size)
            for name, (type_, size) in candidate_fields.items()
        ]
    )


def _get_default_value_for_type(scala_type: str) -> str:
    """Return a default value expression for a Scala type."""
    defaults = {
        "Array[Byte]": "Array.empty[Byte]",
        "Int": "0",
        "Short": "0",
        "Byte": "0",
        "Long": "0L",
        "Boolean": "false",
        "String": '""',
    }
    return defaults.get(scala_type, f"null.asInstanceOf[{scala_type}]")


def _render_group_trait(
    group_name: str,
    common_fields: list[tuple[str, str, int]],
    definitions: dict[str, DefinedType],
) -> str:
    """Render the sealed trait declaration for a group."""
    if not common_fields:
        return f"sealed trait {group_name} extends ByteSequence\n\n"

    lines = [f"sealed trait {group_name} extends ByteSequence {{"]
    for field_name, field_type, field_size in common_fields:
        escaped_name = escape_scala_keyword(field_name)
        scala_type = scala_type_for_member(field_type, field_size, definitions)
        if field_type in definitions:
            scala_type = field_type
        lines.append(f"  def {escaped_name}: {scala_type}")
    lines.append("}\n")
    return "\n".join(lines) + "\n"


def _render_raw_data_class(
    group_name: str,
    group_size: int,
    common_fields: list[tuple[str, str, int]],
    definitions: dict[str, DefinedType],
) -> str:
    """Render the RawData fallback case class for unrecognized tags."""
    s = f"/** Fallback for unrecognized tags in {group_name} group - preserves raw bytes */\n"
    s += f"final case class {group_name}_RawData(\n"
    s += "  tag: Int,\n"
    s += "  rawBytes: Array[Byte]\n"
    s += f") extends {group_name} with JsonSerializable {{\n"
    s += f"  override def SizeInBytes: Int = rawBytes.length + {group_size}\n"
    s += (
        "  override def toByteSeq: Try[Seq[Byte]] = Success(rawBytes.toSeq)\n\n"
    )
    s += f"  def serialize(): String = writeToString(this)({group_name}_RawData.codec)\n"
    s += f"  def serializeToBytes(): Array[Byte] = writeToArray(this)({group_name}_RawData.codec)\n"

    for field_name, field_type, field_size in common_fields:
        escaped_name = escape_scala_keyword(field_name)
        scala_type = scala_type_for_member(field_type, field_size, definitions)
        if field_type in definitions:
            scala_type = field_type
        default = _get_default_value_for_type(scala_type)
        s += f"  override def {escaped_name}: {scala_type} = {default}\n"

    s += "}\n\n"

    # Companion object with jsoniter codec
    s += f"object {group_name}_RawData {{\n"
    s += f"  implicit val codec: JsonValueCodec[{group_name}_RawData] = JsonCodecMaker.make\n"
    s += f"  def deserialize(json: String): {group_name}_RawData = readFromString(json)(codec)\n"
    s += "}\n\n"
    return s


def _find_nested_group_fields(
    member_type: str, definitions: dict[str, DefinedType]
) -> list[tuple[str, str]]:
    """Find fields in a structure whose type is a Group."""
    if member_type not in definitions:
        return []
    member_def = definitions[member_type]
    if not isinstance(member_def, Structure):
        return []
    return [
        (field.name, field.type)
        for field in member_def.as_structure().members
        if field.type in definitions
        and isinstance(definitions[field.type], Group)
    ]


def _render_variant_path(
    group_name: str,
    sorted_members: list[Any],
    member_nested_fields: dict[str, list[tuple[str, str]]],
) -> str:
    """Render the variantPath method for a group."""
    s = f"  def variantPath(value: {group_name}): String = value match {{\n"
    for member in sorted_members:
        nested = member_nested_fields[member.type]
        if nested:
            parts = [f'"{member.name}"']
            parts.extend(
                f"{field_type}.variantPath(v.{field_name})"
                for field_name, field_type in nested
            )
            concatenation = ' + "_" + '.join(parts)
            s += f"    case v: {member.type} => {concatenation}\n"
        else:
            s += f'    case _: {member.type} => "{member.name}"\n'
    s += f'    case _: {group_name}_RawData => "unknown"\n'
    s += "  }\n"
    return s


def _render_group_decoder(
    group_name: str,
    group: Group,
    definitions: dict[str, DefinedType],
) -> str:
    """Render the decode object for a group with variantName and variantPath."""
    offset = group.offset
    tag_end = offset + group.size
    tag_readers = {
        BYTES_1: f"    val tag = bytes({offset}) & 0xFF\n",
        BYTES_2: f"    val tag = BinaryUtils.bytesToUint16LE(bytes, {offset})\n",
        BYTES_4: f"    val tag = BinaryUtils.bytesToUint32LE(bytes, {offset}).toInt\n",
    }

    s = f"object {group_name} {{\n"
    s += f"  def decode(bytes: Array[Byte], streamPositionHead: Long): Try[{group_name}] = {{\n"
    s += f'    if (bytes.length < {tag_end}) return Failure(new Exception("Insufficient bytes for tag"))\n'
    s += tag_readers.get(
        group.size, f"    val tag = bytes({tag_end - 1}) & 0xFF\n"
    )
    if offset:
        # The tag sits inside the data: remove it and keep the bytes around it
        s += f"    val structureBytes = bytes.take({offset}) ++ bytes.drop({tag_end})\n"
    else:
        s += f"    val structureBytes = bytes.drop({group.size})\n"
    s += "    tag match {\n"

    sorted_members = sorted(group.members, key=lambda m: m.value)
    for member in sorted_members:
        tag_value = format_large_int(
            member.value, for_pattern_match=(group.size == BYTES_4)
        )
        s += f"case {tag_value} => {member.type}.decode(structureBytes, streamPositionHead).asInstanceOf[Try[{group_name}]]\n"

    s += f"      case _ => Success({group_name}_RawData(tag, structureBytes))\n"
    s += "    }\n"
    s += "  }\n\n"
    s += f"  def fromBytes(bytes: Array[Byte]): {group_name} =\n"
    s += "    decode(bytes, 0L).get\n\n"

    # Generate variantName (from group member name field)
    s += f"  def variantName(value: {group_name}): String = value match {{\n"
    for member in sorted_members:
        s += f'    case _: {member.type} => "{member.name}"\n'
    s += f'    case _: {group_name}_RawData => "unknown"\n'
    s += "  }\n\n"

    # Detect nested groups and generate variantPath
    member_nested_fields = {
        m.type: _find_nested_group_fields(m.type, definitions)
        for m in sorted_members
    }
    any_nested = any(member_nested_fields.values())

    if any_nested:
        s += _render_variant_path(
            group_name, sorted_members, member_nested_fields
        )
    else:
        s += f"  def variantPath(value: {group_name}): String = variantName(value)\n"

    s += "}\n\n"
    return s


def render_group(
    group_name: str,
    definitions: dict[str, DefinedType],
    templates: dict[str, Any],
    structure_to_groups: dict[str, list[str]] | None = None,
) -> str:
    """Render a Scala group as a sealed trait with decode dispatcher."""
    group = definitions[group_name].as_group()

    if not group.members:
        return ""

    common_fields = find_common_fields(group, definitions)

    s = f"// {group.display_name}\n"
    s += f"// {group.description}\n"
    s += _render_group_trait(group_name, common_fields, definitions)
    s += _render_raw_data_class(
        group_name, group.size, common_fields, definitions
    )
    s += _render_group_decoder(group_name, group, definitions)

    for member in group.members:
        if member.type not in rendered:
            s += render_structure_with_group(
                member.type,
                definitions,
                templates,
                group_name,
                structure_to_groups,
            )

    return s


def render_structure_with_group(  # noqa: PLR0915
    structure_name: str,
    definitions: dict[str, DefinedType],
    templates: dict[str, Any],
    group_name: str,
    structure_to_groups: dict[str, list[str]] | None = None,
) -> str:
    """Render a structure that extends a group trait with jsoniter-scala JSON support."""
    if structure_name in rendered:
        return ""
    rendered.add(structure_name)

    structure = definitions[structure_name].as_structure()
    structure_dict = structure.to_dict()

    # Render any member types first
    s = ""
    for member in structure.members:
        if member.type in definitions and member.type not in rendered:
            s += render_definition(
                member.type, definitions, templates, structure_to_groups
            )

    # Determine all groups this structure belongs to
    all_groups = (
        structure_to_groups.get(structure_name, [group_name])
        if structure_to_groups
        else [group_name]
    )
    extends_clause = " with ".join(all_groups)

    # Build case class extending the group trait(s)
    s += f"// {structure_dict['display_name']}\n"
    s += f"// {structure_dict['description']}\n"
    s += f"final case class {structure_name}(\n"

    # Generate fields
    member_lines = []
    for member in structure_dict.get("members", []):
        escaped_name = _escaped_member_name(member)
        if member["type"] == "reserved":
            member_lines.append(f"  {escaped_name}: Array[Byte],")
        else:
            scala_type = scala_type_for_member(
                member["type"], member["size"], definitions
            )
            comment = (
                f" // {member['description']}"
                if member.get("description")
                else ""
            )
            member_lines.append(f"  {escaped_name}: {scala_type},{comment}")

    s += "\n".join(member_lines)
    s += f"\n) extends {extends_clause} with JsonSerializable {{\n"
    s += f"  override def SizeInBytes: Int = {structure_name}.SizeInBytes\n"
    s += f"  override def toByteSeq: Try[Seq[Byte]] = {structure_name}.encode(this)\n"
    s += "\n"
    s += "  // JSON serialization using jsoniter-scala\n"
    s += f"  def serialize(): String = writeToString(this)({structure_name}.codec)\n"
    s += f"  def serializeToBytes(): Array[Byte] = writeToArray(this)({structure_name}.codec)\n"
    s += "}\n\n"

    # Generate companion object with jsoniter codec
    s += f"object {structure_name} extends ByteSequenceCodec[{structure_name}] {{\n\n"
    s += f"  final val SizeInBytes = {structure_dict['size']}\n\n"
    s += "  // jsoniter-scala codec - derived at compile time\n"
    s += f"  implicit val codec: JsonValueCodec[{structure_name}] = JsonCodecMaker.make\n\n"
    s += "  // Binary decode/encode\n"
    s += f"  override def decode(bytes: Array[Byte], streamPositionHead: Long): Try[{structure_name}] = Try {{\n"
    s += "    fromBytes(bytes)\n"
    s += "  }\n\n"
    s += f"  override def encode(event: {structure_name}): Try[Seq[Byte]] = Try {{\n"
    s += "    toBytes(event)\n"
    s += "  }\n\n"

    # Generate fromBytes (binary deserialization)
    s += f"  def fromBytes(bytes: Array[Byte]): {structure_name} = {{\n"
    s += f"    {structure_name}(\n"
    offset = 0
    for member in structure_dict.get("members", []):
        escaped_name = _escaped_member_name(member)
        decode_expr = decode_call_for_member(member, offset, definitions)
        s += f"      {escaped_name} = {decode_expr},\n"
        offset += member["size"]
    s += "    )\n"
    s += "  }\n\n"

    # Generate toBytes (binary serialization)
    s += f"  def toBytes(event: {structure_name}): Seq[Byte] = {{\n"
    s += "    val bytes = mutable.ArrayBuffer.empty[Byte]\n"
    for member in structure_dict.get("members", []):
        encode_expr = encode_call_for_member(member, definitions)
        s += f"    {encode_expr}\n"
    s += "    bytes.toSeq\n"
    s += "  }\n\n"

    # JSON deserialization methods
    s += "  // JSON deserialization\n"
    s += f"  def deserialize(json: String): {structure_name} = readFromString(json)(codec)\n"
    s += f"  def deserialize(bytes: Array[Byte]): {structure_name} = readFromArray(bytes)(codec)\n"
    s += "}\n\n"

    return s


def render_bit_field(  # noqa: C901, PLR0912, PLR0915
    bit_field_name: str,
    definitions: dict[str, DefinedType],
    templates: dict[str, Any],
) -> str:
    """Render a Scala bit field as a case class with bit manipulation and jsoniter-scala JSON."""
    bit_field = definitions[bit_field_name].as_bit_field()
    bit_field_dict = bit_field.to_dict()

    # Render any member types first
    s = ""
    for member in bit_field.members:
        if member.type in definitions and member.type not in rendered:
            s += render_definition(member.type, definitions, templates)

    # Determine the underlying type for bit operations
    bits = bit_field_dict["size"] * 8
    read_funcs = {
        BITS_8: "bytesToUint8LE",
        BITS_16: "bytesToUint16LE",
        BITS_32: "bytesToUint32LE",
        BITS_64: "bytesToUint64LE",
    }
    write_funcs = {
        BITS_8: "uint8LEtoBytes",
        BITS_16: "uint16LEtoBytes",
        BITS_32: "uint32LEtoBytes",
        BITS_64: "uint64LEtoBytes",
    }
    read_func = read_funcs.get(bits, "bytesToUint32LE")
    write_func = write_funcs.get(bits, "uint32LEtoBytes")

    # Build case class
    s += f"// {bit_field_dict['display_name']}\n"
    s += f"// {bit_field_dict['description']}\n"
    s += f"final case class {bit_field_name}(\n"

    # Generate fields (excluding reserved)
    member_lines = []
    for member in bit_field_dict.get("members", []):
        if member["type"] == "reserved":
            last_bit = member["start"] + member["bits"] - 1
            s += f"  // Reserved: bits {member['start']}-{last_bit}\n"
        else:
            escaped_name = _escaped_member_name(member)
            scala_type = "Int"  # Bit fields are typically small enough for Int
            if member["type"] == "bool":
                scala_type = "Boolean" if member["bits"] == 1 else "Int"
            member_lines.append(f"  {escaped_name}: {scala_type},")

    s += "\n".join(member_lines)
    s += "\n) extends ByteSequence with JsonSerializable {\n"
    s += f"  override def SizeInBytes: Int = {bit_field_name}.SizeInBytes\n"
    s += f"  override def toByteSeq: Try[Seq[Byte]] = {bit_field_name}.encode(this)\n"
    s += "\n"
    s += "  // JSON serialization using jsoniter-scala\n"
    s += f"  def serialize(): String = writeToString(this)({bit_field_name}.codec)\n"
    s += f"  def serializeToBytes(): Array[Byte] = writeToArray(this)({bit_field_name}.codec)\n"
    s += "}\n\n"

    # Generate companion object
    s += f"object {bit_field_name} extends ByteSequenceCodec[{bit_field_name}] {{\n"
    s += f"  final val SizeInBytes = {bit_field_dict['size']}\n\n"
    s += "  // jsoniter-scala codec - derived at compile time\n"
    s += f"  implicit val codec: JsonValueCodec[{bit_field_name}] = JsonCodecMaker.make\n\n"

    s += f"  override def decode(bytes: Array[Byte], streamPositionHead: Long): Try[{bit_field_name}] = Try {{\n"
    s += "    fromBytes(bytes)\n"
    s += "  }\n\n"

    s += f"  override def encode(event: {bit_field_name}): Try[Seq[Byte]] = Try {{\n"
    s += "    toBytes(event)\n"
    s += "  }\n\n"

    # Generate fromBytes
    s += f"  def fromBytes(bytes: Array[Byte]): {bit_field_name} = {{\n"
    s += f"    val rawBits = BinaryUtils.{read_func}(bytes, 0)\n"
    s += f"    {bit_field_name}(\n"

    for member in bit_field_dict.get("members", []):
        if member["type"] == "reserved":
            continue
        escaped_name = _escaped_member_name(member)
        mask = (1 << member["bits"]) - 1
        mask_str = format_large_int(mask)
        shift = member["start"]
        if member["type"] == "bool" and member["bits"] == 1:
            s += f"      {escaped_name} = ((rawBits >> {shift}) & {mask_str}) != 0,\n"
        else:
            s += f"      {escaped_name} = ((rawBits >> {shift}) & {mask_str}).toInt,\n"

    s += "    )\n"
    s += "  }\n\n"

    # Generate toBytes
    scala_raw_type = {8: "Int", 16: "Int", 32: "Int", 64: "Long"}.get(
        bits, "Int"
    )
    s += f"  def toBytes(value: {bit_field_name}): Seq[Byte] = {{\n"
    s += f"    var rawBits: {scala_raw_type} = 0\n"

    for member in bit_field_dict.get("members", []):
        if member["type"] == "reserved":
            continue
        escaped_name = _escaped_member_name(member)
        mask = (1 << member["bits"]) - 1
        mask_str = format_large_int(mask)
        shift = member["start"]
        if member["type"] == "bool" and member["bits"] == 1:
            s += f"    rawBits |= ((if (value.{escaped_name}) 1 else 0) << {shift})\n"
        else:
            s += f"    rawBits |= ((value.{escaped_name} & {mask_str}) << {shift})\n"

    # All write functions work with the rawBits directly
    s += f"    BinaryUtils.{write_func}(rawBits).toSeq\n"
    s += "  }\n\n"

    # JSON deserialization methods
    s += "  // JSON deserialization\n"
    s += f"  def deserialize(json: String): {bit_field_name} = readFromString(json)(codec)\n"
    s += f"  def deserialize(bytes: Array[Byte]): {bit_field_name} = readFromArray(bytes)(codec)\n"
    s += "}\n\n"

    return s
