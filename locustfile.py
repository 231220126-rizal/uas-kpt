import os
from locust import HttpUser, task, events

TOTAL = int(os.getenv("TOTAL", "100"))
sent = 0
stopping = False


@events.request.add_listener
def stop_at_total(**kwargs):
    global sent, stopping
    sent += 1
    if sent >= TOTAL and not stopping:
        stopping = True
        env.runner.quit()


@events.init.add_listener
def save_env(environment, **kwargs):
    global env
    env = environment


class ReadUser(HttpUser):
    @task
    def read(self):
        self.client.get("/books?skip=0&limit=10")


class WriteUser(HttpUser):
    @task
    def write(self):
        self.client.post("/transactions", json={"book_id": 1, "jumlah": 1})
