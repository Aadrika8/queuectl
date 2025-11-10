# QueueCTL – A Simple Task Queue with Background Workers

**QueueCTL** is a lightweight command-line tool that lets you queue tasks and process them in the background using worker processes. It supports automatic retries with exponential backoff and maintains a Dead Letter Queue (DLQ) for tasks that fail too many times.

This project was built to explore how background processing systems work behind the scenes, similar to tools like Celery, Sidekiq, BullMQ, etc., but in a much simpler and student-friendly way.

---

## ✨ Features

- Add tasks to a queue for background execution
- Run multiple workers in parallel
- Automatic retry mechanism with exponential backoff
- Dead Letter Queue for tasks that failed permanently
- Task output logging
- Persistent storage using SQLite (survives restarts)
- Simple, easy-to-use CLI commands

---

## 🚀 Installation & Setup

### **1. Clone the Repository**

```bash
git clone <your-repo-url>
cd queuectl

