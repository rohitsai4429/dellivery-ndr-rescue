from threading import Lock

_mock_app = None
_initialization_lock = Lock()


def get_in_process_mock_app():
    global _mock_app
    if _mock_app is None:
        with _initialization_lock:
            if _mock_app is None:
                from mock_tms import main as mock_tms

                mock_tms.store.enable_synthetic_only()
                _mock_app = mock_tms.app
    return _mock_app
