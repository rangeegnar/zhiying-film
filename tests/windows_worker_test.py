"""Exercise the optional Windows first-launch read ahead without starting DSH."""
from contextlib import ExitStack
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'host'))
import windows_worker as worker


class Startup(unittest.TestCase):
    def test_warmup_reads_only_bundled_locales_and_never_writes(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            scope = root/'node_modules/@deepseek-ai'
            locale = scope/'plugin/locale'
            locale.mkdir(parents=True)
            public = locale/'en.json'
            public.write_text('{}')
            (locale/'other.txt').touch()
            (scope/'plugin/private.json').touch()
            try:
                (locale/'link.json').symlink_to(scope/'plugin/private.json')
            except OSError:
                pass  # Windows may not grant symbolic link creation.
            original = Path.open
            with patch.object(Path,'open',autospec=True,side_effect=original) as opened:
                worker.warm_locales(root)
                opened.assert_called_once_with(public,'rb')
            with patch.object(Path,'open',side_effect=PermissionError):
                worker.warm_locales(root)

    def test_read_ahead_stays_inside_confined_worker_and_failure_is_optional(self):
        for first in (True,False):
            with self.subTest(first=first), ExitStack() as stack:
                confined = stack.enter_context(patch.object(worker,'confine'))
                call = stack.enter_context(patch.object(worker.subprocess,'call',return_value=17))
                start = stack.enter_context(patch('threading.Thread.start'))
                def unavailable():
                    confined.assert_called_once()
                    raise RuntimeError('no thread available')
                start.side_effect = unavailable
                args = ['node','app.js']
                command = ['--warm-locales',*args] if first else args
                self.assertEqual(worker.run(command),17)
                confined.assert_called_once()
                self.assertEqual(start.call_count,int(first))
                call.assert_called_once_with(args,close_fds=False)
