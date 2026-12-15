#set page(paper: "a4", margin: (x: 1.6cm, y: 1.5cm), numbering: "1")
#set text(font: ("Times New Roman", "Liberation Serif"), size: 12pt, lang: "ru")
#set par(justify: false, leading: 0.65em)
#set heading(numbering: none)
#show heading: set block(above: 1em, below: 0.4em)
#show heading.where(level: 1): set text(size: 14pt)
#show heading.where(level: 2): set text(size: 12pt)
#show raw.where(block: true): it => {
  set text(font: ("DejaVu Sans Mono", "Menlo", "Courier New"), size: 9pt)
  block(
    breakable: false,
    width: 100%,
    fill: luma(245),
    inset: (x: 8pt, y: 6pt),
    radius: 2pt,
    above: 0.7em,
    below: 0.7em,
    it,
  )
}
#set table(inset: 5pt, stroke: 0.4pt)

#align(center)[
  #text(size: 16pt, weight: "bold")[Практическая работа 7] \
  OpenNebula: облачные и туманные вычисления
]

= ЭТАП 0. Стенд

#figure(
  image("hosts.png", width: 72%),
)

= ЭТАП 1. Шаблон MQTT

Шаблон `Edge-MQTT-Broker`: 
- Alpine с Mosquitto 2.1.4
- 1 CPU
- 256 МБ


= ЭТАП 2. KVM и сравнение

`kvm-alpine-test`:
- 1 CPU
- 256 МБ

#figure(
  image("instances.png", width: 70%),
)

#figure(
  table(
    columns: (1.3fr, 1fr, 1fr),
    [*Показатель*], [*KVM*], [*LXC*],
    [Время до RUNNING], [9 с], [14 с],
    [Память], [213 МБ], [18 МБ],
    [Изоляция], [Отдельное гостевое ядро и KVM], [Общее ядро, но namespaces и cgroups],
  ),
)

= ЭТАП 3. Трудности

- Docker вызывал проблемы с сетью, пришлось выключить его
- OpenNebula ставилась очень долго

= Вывод

== Fog Computing

На периферии мало процессора и памяти, а тяжёлая KVM-ВМ держит своё ядро и занимает сотни мегабайт даже в простое. Системный контейнер или микро-ВМ берёт ядро хоста и запускает тот же сервис в разы легче. Если оркестратор умеет только обычные виртуальные машины, такой сервис на шлюз или в магазин просто не поставить.
