# HL7 SIU Appointment Parser

Parses HL7 v2.x SIU^S12 messages from text files and outputs JSON.

## High-Level Design Decisions

**Three-Layer Architecture:**
1. **HL7Message class** - Low-level parsing: splits raw text into segments and provides safe field access
2. **HL7Parser class** - Business logic: extracts appointment data, validates message type, normalizes dates
3. **main() function** - I/O layer: reads files, handles CLI, outputs JSON

**Why this design?**
- Separation of concerns makes testing easier (can test parsing without file I/O)
- Each layer has one job: read → parse → extract
- Easy to add new field extractors without touching file handling

**Key Design Choices:**
- **Manual parsing** - Split by `|` delimiter, handle empty fields with safe indexing
- **Defensive programming** - Check segment existence before accessing, return empty strings instead of crashing
- **Field mapping** - Hard-coded positions based on HL7 v2.5 spec (SCH-1 = appointment ID, etc.)
- **Datetime normalization** - Convert `YYYYMMDDHHMMSS` → `YYYY-MM-DDTHH:MM:SSZ` for standard ISO format

## How to Run the Parser

```bash
python hl7_parser.py sample.hl7
```

**Output:** JSON to stdout with all appointments found in the file.

**Example:**
```bash
python hl7_parser.py sample.hl7 > output.json
```

## How to Run the Tests

**Option 1: Built-in unittest (no installation)**
```bash
python test_hl7_parser.py
```

**Option 2: Using pytest (better output)**
```bash
pip install pytest
python -m pytest test_hl7_parser.py -v
```

**Expected result:** `Ran 16 tests in 0.XXs` with `OK`

## Assumptions and Tradeoffs

**Assumptions:**
- Input is UTF-8 encoded text
- Messages follow HL7 v2.x format with `|` field separator and `^` component separator
- Message type is `SIU^S12` (appointment scheduling)
- Files contain one or more complete messages (each starting with MSH segment)

**Tradeoffs:**

- **Hard-coded field positions**: Simple and fast for standard HL7 v2.5. Alternative would be config file but adds complexity.
- **Return empty strings for missing data**: Parser doesn't crash, caller decides how to handle. Could throw exceptions but that's too strict.
- **SCH segment required**: Must have appointment ID to be valid. Could generate IDs but that violates data integrity.
- **Store all appointments in memory**: Simple for typical use cases. Could stream for huge files but not needed here.

**Edge Cases Handled:**
- Missing optional segments (PID, PV1) → return empty values
- Empty fields (`||`) → return empty strings
- Multiple messages per file → parse each independently
- Invalid message type → raise clear error with message type found
- Malformed datetime → return empty string instead of crashing

**What's NOT Supported:**
- Other message types (ADT, ORM, etc.) - only SIU^S12
- Repeating segments (assumes one PID, one PV1 per message)
- Custom field separators (assumes `|` and `^`)
- Escape sequences in text fields

## Code Structure

```
hl7_parser.py
├── HL7Message           # Splits message into segments, provides field access
│   ├── _split_segments  # Parse raw text into dict of segments
│   ├── get_segment      # Get first segment of given type
│   └── get_field        # Safely access field by index
│
├── HL7Parser            # Main parsing logic
│   ├── parse_file       # Read file, split into messages, parse each
│   ├── parse_message    # Validate and extract appointment data
│   ├── _extract_*       # Individual field extractors (patient, provider, etc.)
│   └── _normalize_*     # Date/datetime converters
│
└── main()               # CLI interface
```

## Field Mappings

Based on HL7 v2.5 specification:

**MSH (Message Header):**
- Field 8: Message type (must be `SIU^S12`)

**SCH (Schedule):**
- Field 1: Appointment ID (required)
- Field 8: Reason
- Field 12: Datetime (YYYYMMDDHHMMSS format)
- Field 14: Location

**PID (Patient):**
- Field 3: Patient ID
- Field 5: Name (format: `Last^First^Middle`)
- Field 7: Date of birth (YYYYMMDD format)
- Field 8: Gender

**PV1 (Patient Visit):**
- Field 7: Attending doctor (format: `ID^Last^First`)

**Note:** Array indices are shifted by 1 because segment type occupies index 0.

## Testing Strategy

**Unit Tests (16 total):**

*Parsing Logic:*
- Valid message with all fields
- Missing MSH segment (should fail)
- Invalid message type (should fail)
- Missing SCH segment (should fail)
- Missing PID segment (should return empty patient)
- Missing PV1 segment (should return empty provider)
- Empty fields in segments

*Data Normalization:*
- Full datetime: `20250502130000` → `2025-05-02T13:00:00Z`
- Date only: `20250502` → `2025-05-02T00:00:00Z`
- Invalid datetime → empty string
- Date: `19850210` → `1985-02-10`

*File Handling:*
- Multiple messages in one file
- File not found error
- Component separators in names (`Last^First^Middle`)

*Integration:*
- Complete end-to-end workflow

**What's NOT Tested:**
- Performance with large files (out of scope)
- Concurrent file access (single-threaded design)
- Network errors (file system only)

## Example Usage

**Command Line:**

```bash
python hl7_parser.py appointments.hl7
```

**As Module:**

```python
from hl7_parser import HL7Parser

parser = HL7Parser()
appointments = parser.parse_file('data.hl7')

for appt in appointments:
    print(f"{appt['patient']['first_name']} - {appt['appointment_datetime']}")
```

**Error Handling:**
```python
from hl7_parser import HL7Parser, HL7ParseError

parser = HL7Parser()
try:
    appointments = parser.parse_file('data.hl7')
except HL7ParseError as e:
    print(f"Parse failed: {e}")
```

## Sample Input/Output

**Input (sample.hl7):**
```
MSH|^~\&|EPIC|UCSF|SCHEDULING|HOSPITAL|20260110190000||SIU^S12|MSG001|P|2.5
SCH|APPT001|123456||||||Cardiology Checkup||||20260120093000||Clinic B Room 101
PID|||P10001||Adams^Alice^C||19921015|F
PV1||O|||||D11223^Chen^David
```

**Output:**
Parsing sample.hl7 with hl7_parser.py
JSON format :
{
  "appointments": [
    {
      "appointment_id": "APPT001",
      "appointment_datetime": "2026-01-20T09:30:00Z",
      "patient": {
        "id": "P10001",
        "first_name": "Alice",
        "last_name": "Adams",
        "dob": "1992-10-15",
        "gender": "F"
      },
      "provider": {
        "id": "D11223",
        "name": "Dr. David Chen"
      },
      "location": "Clinic B Room 101",
      "reason": "Cardiology Checkup"
    }
  ],
  "count": 1
}
```