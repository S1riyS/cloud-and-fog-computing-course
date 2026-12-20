# Сдача ЛР4: в архиве ровно 4 файла из docs/TASK.md, в корне архива.
ROOT := $(abspath $(dir $(lastword $(MAKEFILE_LIST))))
ARCHIVE := $(ROOT)/lab4_413732.zip

BROKEN := $(ROOT)/src/broken_manifest.yaml
FIXED := $(ROOT)/src/fixed_manifest.yaml
EVIDENCE := $(ROOT)/report/incident_evidence.log
REPORT := $(ROOT)/report/engineering_report.md

.PHONY: archive clean

archive: $(ARCHIVE)

$(ARCHIVE): $(BROKEN) $(FIXED) $(EVIDENCE) $(REPORT)
	rm -f $@
	zip -j -X $@ $(BROKEN) $(EVIDENCE) $(FIXED) $(REPORT)
	python3 -c 'import sys,zipfile; p=sys.argv[1]; need=["broken_manifest.yaml","incident_evidence.log","fixed_manifest.yaml","engineering_report.md"];\
z=zipfile.ZipFile(p); names=z.namelist(); missing=[n for n in need if n not in names]; extra=[n for n in names if n not in need];\
assert not missing and not extra and len(names)==4, "архив не соответствует docs/TASK.md: missing=%s extra=%s"%(missing,extra);\
print("архив:", p); print("\n".join(names))' $@

clean:
	rm -f $(ARCHIVE)
