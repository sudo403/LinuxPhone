import sys,unittest,struct
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
import storage

class TestProtocol(unittest.TestCase):
    def test_wire(self):
        mock=storage.Snapshot({1:b'fixture'})
        self.assertEqual(mock.handle(8,struct.pack('<IIQ',1,4,2)),(0,b'xtur'))
        self.assertEqual(mock.handle(8,struct.pack('<IIQ',1,4097,0)),(2,b''))
        self.assertEqual(mock.handle(16,b''),(5,b''))
