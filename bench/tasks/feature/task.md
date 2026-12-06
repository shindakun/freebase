Implement cfgparse.py to this spec. The file has the API stubs. Add your own tests if you want; a hidden test suite scores the result.

Format, one item per line:
- Blank lines are ignored. Lines whose first non-space character is # or ; are comments.
- [name] starts a section. Section names are case-sensitive. Lines before the first section belong to the section "".
- key = value sets a key. Keys are case-insensitive and stored lowercased. Whitespace around the key and the value is stripped. A later value for the same key in the same section replaces the earlier one.
- A value in double quotes keeps its inner whitespace and supports the escapes \n, \t, \" and \\. Any other escape is a ParseError.
- include = PATH in section "" loads another file at that point. PATH is relative to the folder of the file that holds the include. Its keys merge as if its text were in place of the include line; later definitions win. The include line itself is not stored. After the include, parsing continues in section "" of the including file. An include cycle raises CycleError.
- Any other line is a ParseError. ParseError has .lineno (1-based) and .path for the file that holds the bad line.

Interpolation, applied after all files are loaded:
- ${key} refers to a key in the same section, then in section "".
- ${section.key} refers to a key in another section. The section part ends at the last dot.
- ${env:NAME} reads the environment variable NAME. A missing variable becomes the empty string.
- $$ is a literal $. A $ followed by any other character stays as is.
- References resolve recursively: a referenced value is resolved first, then inserted as is. Inserted text is not scanned again. A reference cycle raises CycleError. A reference to a missing key raises KeyError.
- Quoted values are interpolated too.

API: load(path) returns dict[str, dict[str, str]], every section that appears, including "" when it has keys.
