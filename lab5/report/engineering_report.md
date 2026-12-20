# Инженерный отчет по лабораторной работе №5

## Управление ресурсами и гарантии QoS в легковесном Kubernetes (MicroShift / MINC)

* **ФИО студента:** Анкудинов Кирилл Константинович
* **Группа / ID:** 413732
* **Выбранный вариант:** Вариант C: "Three-Tier Resiliency under Node Pressure" (отказоустойчивость трехуровневого приложения)

---

## 1. Введение и цель работы

Цель работы — исследовать распределение CPU и оперативной памяти в MicroShift, классы QoS (`Guaranteed`, `Burstable`, `BestEffort`) и поведение оркестратора при дефиците ресурсов узла (`Node Pressure`).

По варианту C на слабом edge-узле моделируется трехуровневая система: база данных класса `Guaranteed`, API-шлюз класса `Burstable` и фоновый логгер класса `BestEffort`. После одновременной нагрузки на память и процессор нужно оценить доступность сервисов и показать, что изоляция критического уровня сохраняет ядро системы, когда второстепенный логгер сбрасывается первым.

---

## 2. Конфигурация стенда и манифесты

* **Среда выполнения:** MicroShift / MINC (в контейнере), контекст `microshift`, узел `127.0.0.1.nip.io` в состоянии `Ready`, версия `v1.32.8`. Память узла `8124256Ki`, CPU `12`. До нагрузки `MemoryPressure=False`.
* **Созданные манифесты (`qos_manifests.yaml`):**
  * Под 1 (`Guaranteed`): `qos-guaranteed-pod`, роль базы данных. Лимиты и запросы равны: CPU `500m`, память `256Mi`.
  * Под 2 (`Burstable`): `qos-burstable-pod`, роль API-шлюза. Лимиты превышают запросы: CPU `200m`/`800m`, память `128Mi`/`256Mi`.
  * Под 3 (`BestEffort`): `qos-besteffort-pod`, роль логгера. Секция ресурсов отсутствует.

После `kubectl apply -f src/qos_manifests.yaml` все три пода перешли в `Running`. Проверка `kubectl get pods -o custom-columns=NAME:.metadata.name,QOS:.status.qosClass,STATUS:.status.phase` показала классы `Guaranteed`, `Burstable` и `BestEffort`.

---

## 3. Ход проведения эксперимента и стресс-тест

Перед нагрузкой поды пересозданы, все три были `Running` с `restartCount=0`. Скрипт `src/load_generator.py` запущен внутри контейнера `microshift`, чтобы выделенная память учитывалась узлом. Нагрузка шла одновременно: 6 CPU-workers и рост памяти чанками по 128 МБ. Лог пишет время UTC.

```text
❯ kubectl delete -f src/qos_manifests.yaml
❯ kubectl apply -f src/qos_manifests.yaml
❯ kubectl get pods -o custom-columns=NAME:.metadata.name,QOS:.status.qosClass,STATUS:.status.phase,RESTARTS:.status.containerStatuses[0].restartCount
NAME                 QOS          STATUS    RESTARTS
qos-besteffort-pod   BestEffort   Running   0
qos-burstable-pod    Burstable    Running   0
qos-guaranteed-pod   Guaranteed   Running   0
❯ docker exec -w /tmp microshift python3 /tmp/load_generator.py
```

Рост памяти остановлен на 6016 МБ, когда `MemAvailable` стал 169 МБ. На пике used 7396 MiB из 7933 MiB, swap заполнен 1023/1023. Условие kubelet `MemoryPressure` осталось `False`: дефицит закрыл kernel OOM killer.

* **Наблюдаемое поведение подов при нагрузке:**
  * *Как повел себя `Guaranteed` под:* `qos-guaranteed-pod` остался `Running` с `restartCount=0`. `Last State` пустой, процесс `Guaranteed started` не перезапускался. Изоляция критического уровня сохранила базу данных.
  * *Как повел себя `Burstable` под:* `qos-burstable-pod` остался `Running` с `restartCount=0`. CPU throttling не зафиксирован: контейнер только выполняет `sleep`, рабочей очереди запросов нет. При пике шлюз не был убит.
  * *Как повел себя `BestEffort` под:* `qos-besteffort-pod` стал первой жертвой. Во время удержания пика процесс логгера исчез. `describe` показал `Last State: Terminated`, `Reason: OOMKilled`, exit `137`, `Finished: 16:51:54 +0300`, `restartCount=1`. После освобождения памяти kubelet перезапустил контейнер, текущий статус снова `Running`.
* **Анализ логов (`execution_metrics.log`):**

  ```text
  2026-12-20 13:50:45,445 [INFO] START: Lab 5 workload execution started.
  2026-12-20 13:50:45,592 [INFO] START: Combined CPU and memory stress test initiated.
  2026-12-20 13:51:51,395 [INFO] STATE LOAD: MemAvailable=169 MB
  2026-12-20 13:51:51,399 [INFO] [OOM_EVENT] Growth stopped: memavailable-low after 6016 MB
  2026-12-20 13:51:51,667 [INFO] STATE PEAK: qos-besteffort-pod pids_before=14406 pids_now=14406
  2026-12-20 13:51:54,014 [INFO] [OOM_EVENT] BestEffort process changed during hold.
  2026-12-20 13:51:54,220 [INFO] STATE PEAK_HOLD: qos-besteffort-pod pids_before=14406 pids_now=-
  2026-12-20 13:51:54,373 [INFO] STOP: CPU stress test completed.
  2026-12-20 13:51:54,374 [INFO] STOP: Memory stress test finished.
  2026-12-20 13:51:56,562 [INFO] STATE AFTER: qos-guaranteed-pod Guaranteed Running ready=True restarts=0 state=running last=- exit=-
  2026-12-20 13:51:56,562 [INFO] STATE AFTER: qos-burstable-pod Burstable Running ready=True restarts=0 state=running last=- exit=-
  2026-12-20 13:51:56,562 [INFO] STATE AFTER: qos-besteffort-pod BestEffort Running ready=True restarts=1 state=running last=OOMKilled exit=137
  2026-12-20 13:51:56,562 [INFO] STOP: Lab 5 workload execution finished successfully.
  ```

Подтверждение через `describe` и dmesg:

```text
❯ kubectl describe pod qos-besteffort-pod
    Last State:     Terminated
      Reason:       OOMKilled
      Exit Code:    137
      Finished:     Sun, 20 Dec 2026 16:51:54 +0300
    Restart Count:  1
QoS Class:                   BestEffort
❯ kubectl describe pod qos-guaranteed-pod
    Restart Count:  0
QoS Class:                   Guaranteed
❯ kubectl describe pod qos-burstable-pod
    Restart Count:  0
QoS Class:                   Burstable
```

```text
[Sun Dec 20 13:51:51 2026] Out of memory: Killed process 61950 (python3) ... oom_score_adj:1000
```

Убитый процесс находился в cgroup `kubepods-besteffort`. Это совпадает с классом BestEffort и с `oom_score_adj=1000`.

---

## 4. Выводы

Иерархия QoS на узле соблюдена. При одновременной нагрузке на CPU и память логгер класса `BestEffort` был убит первым. API-шлюз класса `Burstable` и база данных класса `Guaranteed` сохранили `restartCount=0`. Критическое ядро трёхуровневой системы осталось работоспособным, когда второстепенный логгер был сброшен.

`MemoryPressure=False` не означает отсутствие дефицита: swap был заполнен, `MemAvailable` падал ниже 200 МБ, после чего сработал OOM killer. Для сдачи зафиксированы фактические состояния: Guaranteed и Burstable — `Running`, BestEffort — `OOMKilled` с последующим рестартом.
