import sys
import signal


def signal_handler(signum, frame):
    print("\nGoodbye!")
    sys.exit(128 + signum)


def setup_signals():
    signals = [
        signal.SIGINT,
        signal.SIGTERM,
        signal.SIGHUP,
        signal.SIGQUIT
    ]

    for sig in signals:
        signal.signal(sig, signal_handler)