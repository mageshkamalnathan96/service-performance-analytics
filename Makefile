.PHONY: install run test clean
install:
	pip install -r requirements.txt
run:
	python -m spa.run
test:
	python -m pytest -q
clean:
	rm -rf data output/*.csv output/*.json output/dashboard.html powerbi/data
