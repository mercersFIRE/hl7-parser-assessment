"""
Unit tests for HL7 SIU Parser
Run with: python -m pytest test_hl7_parser.py -v
or: python test_hl7_parser.py
"""

import unittest
import json
import tempfile
import os
from hl7_parser import HL7Parser, HL7ParseError, HL7Message


class TestHL7Message(unittest.TestCase):
    """Test HL7Message class"""
    
    def test_split_segments(self):
        """Test segment splitting"""
        message = "MSH|field1|field2\nPID|patient1|patient2\nSCH|appt1"
        msg = HL7Message(message)
        
        self.assertIn('MSH', msg.segments)
        self.assertIn('PID', msg.segments)
        self.assertIn('SCH', msg.segments)
    
    def test_get_field_valid(self):
        """Test getting valid field"""
        message = "MSH|field1|field2|field3"
        msg = HL7Message(message)
        segment = msg.get_segment('MSH')
        
        self.assertEqual(msg.get_field(segment, 1), "field1")
        self.assertEqual(msg.get_field(segment, 2), "field2")
    
    def test_get_field_out_of_bounds(self):
        """Test getting field beyond segment length"""
        message = "MSH|field1"
        msg = HL7Message(message)
        segment = msg.get_segment('MSH')
        
        self.assertEqual(msg.get_field(segment, 10, "default"), "default")
    
    def test_get_field_none_segment(self):
        """Test getting field from non-existent segment"""
        message = "MSH|field1"
        msg = HL7Message(message)
        
        self.assertEqual(msg.get_field(None, 1, "default"), "default")


class TestHL7Parser(unittest.TestCase):
    """Test HL7Parser class"""
    
    def setUp(self):
        """Set up test fixtures"""
        self.parser = HL7Parser()
    
    def create_temp_file(self, content: str) -> str:
        """Create temporary file with given content"""
        fd, path = tempfile.mkstemp(suffix='.hl7')
        with os.fdopen(fd, 'w') as f:
            f.write(content)
        return path
    
    def test_parse_valid_message(self):
        """Test parsing a valid SIU message"""
        message = """MSH|^~\\&|SYSTEM|FACILITY|DEST|DEST_FACILITY|20250502130000||SIU^S12|MSG001|P|2.5
SCH|123456|||||||General Consultation||||20250502130000||Clinic A Room 203
PID|||P12345||Doe^John||19850210|M
PV1||O|||||D67890^Smith^Jane"""
        
        result = self.parser.parse_message(message)
        
        self.assertEqual(result['appointment_id'], '123456')
        self.assertEqual(result['patient']['id'], 'P12345')
        self.assertEqual(result['patient']['first_name'], 'John')
        self.assertEqual(result['patient']['last_name'], 'Doe')
        self.assertEqual(result['patient']['dob'], '1985-02-10')
        self.assertEqual(result['patient']['gender'], 'M')
        self.assertEqual(result['provider']['id'], 'D67890')
        self.assertEqual(result['location'], 'Clinic A Room 203')
    
    def test_missing_msh_segment(self):
        """Test handling of missing MSH segment"""
        message = "SCH|123456\nPID|patient"
        
        with self.assertRaises(HL7ParseError) as context:
            self.parser.parse_message(message)
        
        self.assertIn("Missing MSH", str(context.exception))
    
    def test_invalid_message_type(self):
        """Test handling of invalid message type"""
        message = "MSH|^~\\&|SYS|FAC|DEST|DFAC|20250502||ADT^A01|MSG001|P|2.5"
        
        with self.assertRaises(HL7ParseError) as context:
            self.parser.parse_message(message)
        
        self.assertIn("Invalid message type", str(context.exception))
    
    def test_missing_sch_segment(self):
        """Test handling of missing SCH segment"""
        message = "MSH|^~\\&|SYS|FAC|DEST|DFAC|20250502||SIU^S12|MSG001|P|2.5\nPID|patient"
        
        with self.assertRaises(HL7ParseError) as context:
            self.parser.parse_message(message)
        
        self.assertIn("Missing SCH", str(context.exception))
    
    def test_missing_pid_segment(self):
        """Test handling of missing PID segment"""
        message = """MSH|^~\\&|SYS|FAC|DEST|DFAC|20250502||SIU^S12|MSG001|P|2.5
SCH|123456"""
        
        result = self.parser.parse_message(message)
        
        # Should return empty patient data, not crash
        self.assertEqual(result['patient']['id'], '')
        self.assertEqual(result['patient']['first_name'], '')
    
    def test_empty_fields(self):
        """Test handling of empty fields"""
        message = """MSH|^~\\&|SYS|FAC|DEST|DFAC|20250502||SIU^S12|MSG001|P|2.5
SCH|123456|||||||||||
PID|||P12345||Doe^||19850210|"""
        
        result = self.parser.parse_message(message)
        
        self.assertEqual(result['appointment_id'], '123456')
        self.assertEqual(result['patient']['id'], 'P12345')
        self.assertEqual(result['patient']['first_name'], '')
        self.assertEqual(result['patient']['gender'], '')
    
    def test_datetime_normalization(self):
        """Test HL7 datetime normalization"""
        # Full datetime
        dt1 = self.parser._normalize_hl7_datetime("20250502130000")
        self.assertEqual(dt1, "2025-05-02T13:00:00Z")
        
        # Date and time without seconds
        dt2 = self.parser._normalize_hl7_datetime("202505021300")
        self.assertEqual(dt2, "2025-05-02T13:00:00Z")
        
        # Date only
        dt3 = self.parser._normalize_hl7_datetime("20250502")
        self.assertEqual(dt3, "2025-05-02T00:00:00Z")
        
        # Invalid datetime
        dt4 = self.parser._normalize_hl7_datetime("invalid")
        self.assertEqual(dt4, "")
    
    def test_date_normalization(self):
        """Test HL7 date normalization"""
        date1 = self.parser._normalize_hl7_date("19850210")
        self.assertEqual(date1, "1985-02-10")
        
        date2 = self.parser._normalize_hl7_date("invalid")
        self.assertEqual(date2, "invalid")
    
    def test_multiple_messages_in_file(self):
        """Test parsing file with multiple messages"""
        content = """MSH|^~\\&|SYS|FAC|DEST|DFAC|20250502||SIU^S12|MSG001|P|2.5
SCH|123456
PID|||P12345||Doe^John
MSH|^~\\&|SYS|FAC|DEST|DFAC|20250502||SIU^S12|MSG002|P|2.5
SCH|789012
PID|||P67890||Smith^Jane"""
        
        path = self.create_temp_file(content)
        
        try:
            results = self.parser.parse_file(path)
            self.assertEqual(len(results), 2)
            self.assertEqual(results[0]['appointment_id'], '123456')
            self.assertEqual(results[1]['appointment_id'], '789012')
        finally:
            os.unlink(path)
    
    def test_file_not_found(self):
        """Test handling of non-existent file"""
        with self.assertRaises(HL7ParseError) as context:
            self.parser.parse_file("nonexistent.hl7")
        
        self.assertIn("File not found", str(context.exception))
    
    def test_component_separator_in_name(self):
        """Test handling of component separators in names"""
        message = """MSH|^~\\&|SYS|FAC|DEST|DFAC|20250502||SIU^S12|MSG001|P|2.5
SCH|123456
PID|||P12345||Doe^John^Middle||19850210|M"""
        
        result = self.parser.parse_message(message)
        
        self.assertEqual(result['patient']['last_name'], 'Doe')
        self.assertEqual(result['patient']['first_name'], 'John')


class TestIntegration(unittest.TestCase):
    """Integration tests"""
    
    def test_complete_workflow(self):
        """Test complete parsing workflow"""
        content = """MSH|^~\\&|EPIC|UCSF|SCHEDULING|HOSPITAL|20250502130000||SIU^S12|12345|P|2.5
SCH|APP123456|||||||Annual Physical||||20250502140000||Clinic A Room 203
PID|||P12345||Smith^John^A||19800115|M
PV1||O|||||DOC001^Johnson^Emily"""
        
        parser = HL7Parser()
        fd, path = tempfile.mkstemp(suffix='.hl7')
        
        try:
            with os.fdopen(fd, 'w') as f:
                f.write(content)
            
            results = parser.parse_file(path)
            
            self.assertEqual(len(results), 1)
            appt = results[0]
            
            self.assertEqual(appt['appointment_id'], 'APP123456')
            self.assertEqual(appt['appointment_datetime'], '2025-05-02T14:00:00Z')
            self.assertEqual(appt['patient']['id'], 'P12345')
            self.assertEqual(appt['patient']['first_name'], 'John')
            self.assertEqual(appt['patient']['last_name'], 'Smith')
            self.assertEqual(appt['patient']['dob'], '1980-01-15')
            self.assertEqual(appt['patient']['gender'], 'M')
            self.assertEqual(appt['provider']['id'], 'DOC001')
            self.assertIn('Emily', appt['provider']['name'])
            self.assertEqual(appt['location'], 'Clinic A Room 203')
            
        finally:
            if os.path.exists(path):
                os.unlink(path)


if __name__ == '__main__':
    unittest.main()