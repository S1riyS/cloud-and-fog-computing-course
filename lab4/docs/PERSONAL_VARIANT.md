### Вариант B: «Вечный CrashLoopBackOff» (Медленный старт без `startupProbe`)

- **Суть антипаттерна:** Тяжелое приложение прогревает кэш при запуске 35 секунд. Инженер поставил `initialDelaySeconds: 10` и агрессивную `livenessProbe`, из-за чего Kubernetes убивает контейнер раньше, чем тот успевает запуститься.
- **Исходный манифест (`broken_manifest.yaml`):**

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: slow-app
spec:
  replicas: 1
  selector:
    matchLabels: { app: probe-demo }
  template:
    metadata:
      labels: { app: probe-demo }
    spec:
      containers:
        - name: app
          image: busybox:1.36
          # Имитация долгой инициализации (35 сек) перед открытием порта/файла готовности
          command: ["sh", "-c", "sleep 35 && touch /tmp/healthy && sleep 3600"]
          livenessProbe:
            exec:
              command: ["test", "-f", "/tmp/healthy"]
            initialDelaySeconds: 10
            periodSeconds: 5
            failureThreshold: 3
```

- **Инъекция сбоя:** Происходит автоматически сразу после `kubectl apply -f broken_manifest.yaml`.
- **Ожидаемый эффект:** Контейнер никогда не доходит до 35-й секунды — на 25-й секунде Kubernetes принудительно убивает его (`Killing container`), и под уходит в вечный цикл `CrashLoopBackOff`.
- **Задача на исправление:** Внедрите `startupProbe` с достаточным запасом времени на старт (например, `periodSeconds: 5`, `failureThreshold: 10`), а для `livenessProbe` оставьте быструю проверку после старта с минимальной задержкой (`initialDelaySeconds: 0`). Объясните в отчете, почему `startupProbe` лучше, чем просто завышенный `initialDelaySeconds: 60`.
