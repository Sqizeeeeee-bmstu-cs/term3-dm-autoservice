"""Одна фоновая операция; Tk обновляется только опросом очереди из главного потока."""

import queue
import threading


class Jobs:
    def __init__(self, root):
        self.root = root
        self.busy = False
        self.cancel_event = threading.Event()
        self.thread = None
        self.closed = False

    def start(self, work, done):
        if self.busy:
            raise ValueError("Дождитесь завершения текущей операции.")
        self.busy = True
        self.cancel_event = threading.Event()
        messages = queue.Queue()

        def run():
            try:
                messages.put((work(self.cancel_event), None))
            except Exception as error:
                messages.put((None, str(error)))

        self.thread = threading.Thread(target=run, daemon=True)
        self.thread.start()

        def poll():
            if self.closed:
                return
            try:
                result, error = messages.get_nowait()
            except queue.Empty:
                self.root.after(60, poll)
            else:
                self.busy = False
                done(result, error)

        self.root.after(60, poll)

    def cancel(self):
        self.cancel_event.set()

    def close(self):
        self.closed = True
        self.cancel()
        if self.thread is not None:
            self.thread.join(timeout=3)
