import time


def run(jobs):
    """Операции выполняются последовательно. Интервал отсчитывается после завершения."""
    schedule = [(time.monotonic(), interval, action) for interval, action in jobs]
    while True:
        index = min(range(len(schedule)), key=lambda i: schedule[i][0])
        due, interval, action = schedule[index]
        time.sleep(max(0, due - time.monotonic()))
        action()
        schedule[index] = (time.monotonic() + interval, interval, action)
