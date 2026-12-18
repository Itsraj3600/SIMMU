import unittest

from pipeline import StdoutGate


class BrokenPipeStream:
    def write(self, value):
        raise OSError("parent pipe is closed")

    def flush(self):
        raise OSError("parent pipe is closed")

    def close(self):
        raise OSError("parent pipe is closed")


class StdoutGateTests(unittest.TestCase):
    def test_closed_parent_pipe_falls_back_without_crashing(self):
        gate = StdoutGate(BrokenPipeStream())
        self.assertEqual(gate.write("wake event"), len("wake event"))
        gate.flush()
        gate.emit(["speech result"])
        self.assertTrue(gate._real.writable())
        gate._real.close()

    def test_captured_output_is_buffered_until_released(self):
        import io

        stream = io.StringIO()
        gate = StdoutGate(stream)
        gate.begin_capture()
        gate.write("SPEECH:hello\n")
        self.assertEqual(gate.end_capture(), ["SPEECH:hello"])
        self.assertEqual(stream.getvalue(), "")


if __name__ == "__main__":
    unittest.main()
