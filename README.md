# BABFT Compact format, version 2

A text format for **Build A Boat For Treasure** builds. It is smaller than JSON because it omits default values, reuses repeated values and can store positions as offsets.

| File | Contents |
|---|---|
| `compact.py` | Reference parser (Python 3.8+, no dependencies) |
| `examples/example.build` | Sample build |
| `examples/example.json` | The same build after parsing |

## 1. File layout

A file is a header (lines starting with `#`) followed by the body: blocks separated by `_`. Line breaks inside the body are ignored.

```
#BlockTypes:PlasticBlock,Piston
#Ver:2
#MSchema:1=ExtendLength
#DefaultState:j
#DefaultColor:A5A5A5
0/0,0,0_1/4,0,0[2,.4,2{FF0000@5
```

This is a grey plastic block at the origin and a red piston at x = 4, sized 2 x 0.4 x 2, with `ExtendLength` 5.

## 2. Header

| Line | Required | Meaning |
|---|---|---|
| `#BlockTypes:A,B` | yes | Type names. Blocks refer to them by index, starting at 0 |
| `#Ver:2` | yes | Format version |
| `#DefaultState:x` | yes | State code for blocks without `(` |
| `#DefaultColor:RRGGBB` | yes | Color for blocks without `{` |
| `#MSchema:0=K1,K2;1=*K3` | no | Mechanism setting names per type index (section 6) |
| `#ColorCodes:B=RRGGBB,C=RRGGBB` | no | One-letter aliases for frequent colors |
| `#PosMode:D` | no | Positions are offsets from the previous block |

`D` is the only position mode. With it, the first block is offset from `0,0,0`. Without the line, positions are absolute. Rotation and size are never relative.

## 3. Block syntax

```
type/x,y,z\rx,ry,rz[sx,sy,sz(S{color)density}transparency@values]links
```

Only `type/position` is required. There are no closing brackets: a field ends where the next marker begins.

| Marker | Field | If absent |
|---|---|---|
| `/` | Position in studs | always present |
| `\` | Rotation in degrees, `R = Rz * Ry * Rx` | `0,0,0` |
| `[` | Size in studs | `2,2,2` |
| `(` | State code (section 4) | `#DefaultState` |
| `{` | Color: `RRGGBB` or a color code | `#DefaultColor` |
| `)` | Density | not set |
| `}` | Exact transparency, overrides the state code | taken from the state |
| `@` | Mechanism values (section 6) | none |
| `]` | Links (section 7) | none |

A block's ID is its position in the file, starting at 1.

Leading zeros may be omitted: `.5`, `-.5`.

## 4. State code

One character holds `Anchored`, `CanCollide`, `CastShadow` and the transparency step `T`:

```
index = Anchored*20 + CanCollide*10 + CastShadow*5 + T
```

| T | 0 | 1 | 2 | 3 | 4 |
|---|---|---|---|---|---|
| Transparency | 0 | 0.25 | 0.5 | 0.75 | 1 |

The index (0 to 39) is written as a Base64 character: `A-Z` = 0-25, `a-n` = 26-39.

| Code | Index | Anchored | CanCollide | CastShadow | Transparency |
|---|---|---|---|---|---|
| `j` | 35 | yes | yes | yes | 0 |
| `Z` | 25 | yes | no | yes | 0 |
| `h` | 33 | yes | yes | no | 0.75 |
| `A` | 0 | no | no | no | 0 |

To decode: `Anchored = index // 20`, `CanCollide = index // 10 % 2`, `CastShadow = index // 5 % 2`, `T = index % 5`.

Any other transparency value is written after `}`, for example `(Z}.33`.

## 5. Back-references

Repeated numbers can be named with a letter (`a-z`, `A-Z`, at most 52 per file).

| Written | Meaning |
|---|---|
| `30a` | The number 30, remembered as `a` |
| `a` as one component, as in `a,0,4` | The number stored in `a` |
| `4,1,2b` | A whole vector; if `b` later fills an entire field, it repeats all three numbers |

Whole-vector references are separate for position, rotation and size. With `#PosMode:D`, a position reference stores the offset, not the absolute position.

Because of back-references, offsets and positional IDs, blocks cannot be reordered or removed by editing the text. Parse the whole file, change the blocks, then write it again.

## 6. Mechanism values

Settings of mechanism blocks (piston length, sign text and so on) follow `@`.

**By schema.** Names are declared once in `#MSchema`; blocks list only the values, in the same order.

| Header | Block tail | Result |
|---|---|---|
| `#MSchema:0=ExtendLength` | `@5` | `ExtendLength = 5` |
| `#MSchema:0=Flag,Speed` | `@F,30` | `Flag = false`, `Speed = 30` |
| `#MSchema:0=*ReverseSpin,NoWelds` | `@01` | `ReverseSpin = false`, `NoWelds = true` |

`*` marks a type whose settings are all booleans: one digit each, no commas.

**Explicit.** If a block's set of settings differs from the schema, names are written inline: `@!Speed:50,Flag:T`.

**Value types**

| Written | Type |
|---|---|
| `T`, `F` | boolean |
| `30`, `1.5` | number |
| `~...` | JSON (list or object), escaped |
| anything else | string, escaped |

**Escaping.** Inside strings, names and JSON, these characters are written as `%XX` (UTF-8 bytes): `% _ / \ [ ] ( ) { } @ , : ; < > = * ! ~ #`, line breaks and tabs, and leading or trailing spaces. Example: `Hello%2C BABFT%21` means `Hello, BABFT!`.

## 7. Links

Links are stored on the block that receives the signal and list the source block IDs.

]F23,45;U7:5;<Custom Name>3
Part	Meaning
F23,45	Blocks 23 and 45 drive BindFire
U7:5	Block 7 drives BindUp with key 5
<Custom Name>3	Block 3 drives the input Custom Name

Letters: F BindFire, U BindUp, D BindDown, L BindLeft, R BindRight. The :key suffix is omitted when the key is -1.

## 8. How links are shortened

A block never writes its own ID: the ID is its position in the file. IDs appear only inside links, to name the source blocks. Blocks without incoming links have no ] part.

Take a piston that is block 4, driven by switches 1, 2 and 3:

[[1,"BindUp",-1], [2,"BindUp",-1], [3,"BindDown",-1]]     full list
]U1,2;D3                                                  Compact
The receiver is not named: it is the block that carries the link.
Input names become one letter: BindUp is U, BindDown is D.
Sources of the same input share the letter and are separated by ,.
Different inputs are separated by ;.
Key -1 is omitted. Any other key follows the source ID: U1:5.
