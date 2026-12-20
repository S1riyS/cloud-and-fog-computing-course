# Сдача ЛР5: в архиве ровно 4 файла из docs/TASK.md, в корне архива.
ROOT := $(abspath $(dir $(lastword $(MAKEFILE_LIST))))
ARCHIVE := $(ROOT)/lab5_413732.zip

MANIFEST := $(ROOT)/src/qos_manifests.yaml
METRICS := $(ROOT)/report/execution_metrics.log
PERF := $(ROOT)/report/qos_performance_report.json
REPORT := $(ROOT)/report/engineering_report.md

.PHONY: archive clean

archive: $(ARCHIVE)

$(ARCHIVE): $(MANIFEST) $(METRICS) $(PERF) $(REPORT)
	rm -f $@
	zip -j -X $@ $(MANIFEST) $(METRICS) $(PERF) $(REPORT)
	python3 -c 'import sys,zipfile; p=sys.argv[1]; need=["qos_manifests.yaml","execution_metrics.log","qos_performance_report.json","engineering_report.md"];\
z=zipfile.ZipFile(p); names=z.namelist(); missing=[n for n in need if n not in names]; extra=[n for n in names if n not in need];\
assert not missing and not extra and len(names)==4, "архив не соответствует docs/TASK.md: missing=%s extra=%s"%(missing,extra);\
print("архив:", p); print("\n".join(names))' $@

clean:
	rm -f $(ARCHIVE)
