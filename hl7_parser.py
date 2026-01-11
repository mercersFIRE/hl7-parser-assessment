"""
HL7 SIU S12 Appointment Parser
Parses HL7 v2.x SIU messages into structured JSON format
"""

import json
import sys
from datetime import datetime
from typing import Dict, List, Optional


class HL7ParseError(Exception):
    """Custom exception for HL7 parsing errors"""
    pass


class HL7Message:
    """Represents a parsed HL7 message"""
    
    def __init__(self, raw_message: str):
        self.raw = raw_message
        self.segments = self._split_segments(raw_message)
        
    def _split_segments(self, message: str) -> Dict[str, List[str]]:
        """Split message into segments organized by type"""
        segments = {}
        lines = message.strip().split('\n')
        
        for line in lines:
            line = line.strip().replace('\r', '')
            if not line:
                continue
                
            fields = line.split('|')
            if len(fields) < 1:
                continue
                
            segment_type = fields[0]
            if segment_type not in segments:
                segments[segment_type] = []
            segments[segment_type].append(fields)
            
        return segments
    
    def get_segment(self, segment_type: str) -> Optional[List[str]]:
        """Get first segment of given type"""
        if segment_type in self.segments and self.segments[segment_type]:
            return self.segments[segment_type][0]
        return None
    
    def get_field(self, segment: Optional[List[str]], index: int, default: str = "") -> str:
        """Safely get field from segment at given index"""
        if segment is None or index >= len(segment):
            return default
        field_value = segment[index] if index < len(segment) else default
        return field_value.strip() if field_value else default


class HL7Parser:
    """Parser for HL7 SIU messages"""
    
    def __init__(self):
        self.field_separator = '|'
        self.component_separator = '^'
    
    def parse_file(self, filepath: str) -> List[Dict]:
        """Parse HL7 file and return list of appointment dictionaries"""
        try:
            with open(filepath, 'r', encoding='utf-8') as f:
                content = f.read()
        except FileNotFoundError:
            raise HL7ParseError(f"File not found: {filepath}")
        except Exception as e:
            raise HL7ParseError(f"Error reading file: {str(e)}")
        
        # Split multiple messages (messages start with MSH)
        messages = self._split_messages(content)
        
        appointments = []
        for msg_text in messages:
            if msg_text.strip():
                try:
                    appointment = self.parse_message(msg_text)
                    appointments.append(appointment)
                except HL7ParseError as e:
                    print(f"Warning: Skipping invalid message - {str(e)}", file=sys.stderr)
        
        return appointments
    
    def _split_messages(self, content: str) -> List[str]:
        """Split file content into individual messages"""
        messages = []
        current_message = []
        
        for line in content.split('\n'):
            line = line.strip().replace('\r', '')
            if line.startswith('MSH'):
                if current_message:
                    messages.append('\n'.join(current_message))
                current_message = [line]
            elif current_message:
                current_message.append(line)
        
        if current_message:
            messages.append('\n'.join(current_message))
        
        return messages
    
    def parse_message(self, message_text: str) -> Dict:
        """Parse single HL7 message into appointment dictionary"""
        msg = HL7Message(message_text)
        
        # Validate message type
        msh = msg.get_segment('MSH')
        if not msh:
            raise HL7ParseError("Missing MSH segment")
        
        message_type = msg.get_field(msh, 8, "")
        if not message_type.startswith('SIU^S12'):
            raise HL7ParseError(f"Invalid message type: {message_type}. Expected SIU^S12")
        
        # Extract appointment data
        appointment = {
            "appointment_id": self._extract_appointment_id(msg),
            "appointment_datetime": self._extract_datetime(msg),
            "patient": self._extract_patient(msg),
            "provider": self._extract_provider(msg),
            "location": self._extract_location(msg),
            "reason": self._extract_reason(msg)
        }
        
        return appointment
    
    def _extract_appointment_id(self, msg: HL7Message) -> str:
        """Extract appointment ID from SCH segment"""
        sch = msg.get_segment('SCH')
        if not sch:
            raise HL7ParseError("Missing SCH segment - cannot extract appointment ID")
        
        # SCH-1: Placer Appointment ID
        appt_id = msg.get_field(sch, 1, "")
        if not appt_id:
            # Try SCH-2: Filler Appointment ID as fallback
            appt_id = msg.get_field(sch, 2, "")
        
        if not appt_id:
            raise HL7ParseError("No appointment ID found in SCH segment")
        
        return appt_id
    
    def _extract_datetime(self, msg: HL7Message) -> str:
        """Extract and normalize appointment datetime from SCH segment"""
        sch = msg.get_segment('SCH')
        if not sch:
            return ""
        
        # SCH-11: Appointment Timing/Quantity - start datetime
        # Actual position in split array is index 12
        datetime_str = msg.get_field(sch, 12, "")
        
        if not datetime_str:
            return ""
        
        return self._normalize_hl7_datetime(datetime_str)
    
    def _normalize_hl7_datetime(self, hl7_datetime: str) -> str:
        """Convert HL7 datetime (YYYYMMDDHHMMSS) to ISO 8601 format"""
        # Remove any component separators
        hl7_datetime = hl7_datetime.split(self.component_separator)[0]
        
        # HL7 format: YYYYMMDDHHMMSS or variations
        hl7_datetime = hl7_datetime.strip()
        
        try:
            # Parse different HL7 datetime formats
            if len(hl7_datetime) >= 14:
                dt = datetime.strptime(hl7_datetime[:14], '%Y%m%d%H%M%S')
            elif len(hl7_datetime) >= 12:
                dt = datetime.strptime(hl7_datetime[:12], '%Y%m%d%H%M')
            elif len(hl7_datetime) >= 8:
                dt = datetime.strptime(hl7_datetime[:8], '%Y%m%d')
            else:
                return ""
            
            return dt.strftime('%Y-%m-%dT%H:%M:%SZ')
        except ValueError:
            return ""
    
    def _extract_patient(self, msg: HL7Message) -> Dict:
        """Extract patient information from PID segment"""
        pid = msg.get_segment('PID')
        if not pid:
            return {
                "id": "",
                "first_name": "",
                "last_name": "",
                "dob": "",
                "gender": ""
            }
        
        # PID-3: Patient ID
        patient_id = msg.get_field(pid, 3, "")
        
        # PID-5: Patient Name (format: Last^First^Middle)
        patient_name = msg.get_field(pid, 5, "")
        name_parts = patient_name.split(self.component_separator)
        last_name = name_parts[0] if len(name_parts) > 0 else ""
        first_name = name_parts[1] if len(name_parts) > 1 else ""
        
        # PID-7: Date of Birth
        dob = msg.get_field(pid, 7, "")
        if dob:
            dob = self._normalize_hl7_date(dob)
        
        # PID-8: Gender
        gender = msg.get_field(pid, 8, "")
        
        return {
            "id": patient_id,
            "first_name": first_name,
            "last_name": last_name,
            "dob": dob,
            "gender": gender
        }
    
    def _normalize_hl7_date(self, hl7_date: str) -> str:
        """Convert HL7 date (YYYYMMDD) to YYYY-MM-DD format"""
        hl7_date = hl7_date.strip()
        
        try:
            if len(hl7_date) >= 8:
                dt = datetime.strptime(hl7_date[:8], '%Y%m%d')
                return dt.strftime('%Y-%m-%d')
        except ValueError:
            pass
        
        return hl7_date
    
    def _extract_provider(self, msg: HL7Message) -> Dict:
        """Extract provider information from PV1 segment"""
        pv1 = msg.get_segment('PV1')
        if not pv1:
            return {
                "id": "",
                "name": ""
            }
        
        # PV1-7: Attending Doctor (format: ID^Last^First)
        provider_info = msg.get_field(pv1, 7, "")
        provider_parts = provider_info.split(self.component_separator)
        
        provider_id = provider_parts[0] if len(provider_parts) > 0 else ""
        
        # Construct provider name
        if len(provider_parts) > 2:
            name = f"Dr. {provider_parts[2]} {provider_parts[1]}"
        elif len(provider_parts) > 1:
            name = f"Dr. {provider_parts[1]}"
        else:
            name = provider_id
        
        return {
            "id": provider_id,
            "name": name.strip()
        }
    
    def _extract_location(self, msg: HL7Message) -> str:
        """Extract location from SCH segment"""
        sch = msg.get_segment('SCH')
        if not sch:
            return ""
        
        # SCH-13: Placer Contact Location
        # Actual position in split array is index 14
        location = msg.get_field(sch, 14, "")
        return location
    
    def _extract_reason(self, msg: HL7Message) -> str:
        """Extract appointment reason from SCH segment"""
        sch = msg.get_segment('SCH')
        if not sch:
            return ""
        
        # SCH-7: Appointment Reason
        # Actual position in split array is index 8
        reason = msg.get_field(sch, 8, "")
        # Remove component separators if present
        reason = reason.split(self.component_separator)[0]
        return reason


def main():
    """Command-line interface"""
    if len(sys.argv) < 2:
        print("Usage: python hl7_parser.py <input.hl7>")
        sys.exit(1)
    
    filepath = sys.argv[1]
    parser = HL7Parser()
    print(f"Parsing {sys.argv[1]} with {sys.argv[0]}\nJSON format : ")
    
    try:
        appointments = parser.parse_file(filepath)
        
        # Output as JSON
        output = {
            "appointments": appointments,
            "count": len(appointments)
        }
        
        print(json.dumps(output, indent=2))
        
    except HL7ParseError as e:
        print(f"Error: {str(e)}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()