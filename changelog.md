# struct-writer Change Log

## 0.10.2

- Read a group's tag at its `offset` in the Scala renderer instead of always at byte 0
- Include log in rust templates

## 0.10.1

- Bring support back in for python 3.10

## 0.10.0

- Set unused bits and reserved bytes high by default in rust generated code
- Make code generation deterministic by sorting element and group names before iteration
- Escape Scala reserved words (type, package, class, etc.) with backticks in generated code
- Convert undefined/unknown types to `Array[Byte]` in Scala renderer

## 0.9.1

- Fix support for python 3.11, drop support for python 3.10

## 0.9.0

- Switch from `tomllib` to `tomli` to support Python 3.10 and later. Previously we supported only python 3.12 and later.
- Allow pre-serialized bytes to be passed through directly as element values when serializing structures
- Add Scala code generation support
- Add raw types and common field detection for Scala group traits
- Add JSON serialization for Scala using jsoniter-scala
- Add JSON deserialization for Scala

## 0.8.2

- Test and support python 3.14
- Add debug output for failed rust member parsing

## 0.8.1

- Fix: Restore default template for rust

## 0.8.0

- Fix json serialization of bitfields.
- Add --version option to command line

## 0.7.1

- Fix missing use of bit_field_size

## 0.7.0

- Log error when bitfield members are too large for the bitfield size
- Allow offset group tag to cover compatibility with pre-existing structures

## 0.6.5

- Clean up linting errors
- Update dependencies
- Add debug logs for serializing and deserializing structures

## 0.6.4

- Add bool as a primitive type

## 0.6.3

- Return error instead of asserting when the size is too small

## 0.6.2

- Check that input slice is at least as large as the tag enum

## 0.5.4

- Add "reserved" as a primitive type

## 0.5.3

- Configure group header in rust template

## 0.5.2

- Change default language to C for backwards compatability

## 0.5.1

- Fix issue with struct-writer referencing example for rust template

## 0.5.0

- Implement templating for rust
- Add option to specify language in use

## 0.4.11

- Revert back to 0.4.8 functionality

## 0.4.10

- Fix union size calculation

## 0.4.9

- Seperate out union definition from the group structure to enable support for languages that do not allow anonymous unions embedded in the structure.

## 0.4.6

- Fall back to returning bytes when we fail to parse data

## 0.4.4

### Features

- Support python 3.11 - 3.12

### Fixes

- Handle enums with negative values
- Support signed integers in bitfields

## 0.4.3

### Change

- Remove the `_u` from the group union structure name

## 0.4.2

### Fixes

- Generate bit-mask correctly when parsing bit-fields

## 0.4.1

### Fixes

- Handle bytes and str data types when parsing bytes

## 0.4.0

### Features

- Convert from bytes to json using provided definitions
- Assert structures' size matches the total of the member sizes

### Change

- Group definitions now require `size` attribute

## 0.3.1

### Features

- Convert bit-fields into bytestrings

## 0.3.0

### Features

- Add bit-field type to definitions
- Generate bit-field code from templates and definitions
