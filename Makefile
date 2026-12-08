.PHONY: setup seed test eval run demo-reset

setup:
	python tasks.py setup

seed:
	python tasks.py seed

test:
	python tasks.py test

eval:
	python tasks.py eval

run:
	python tasks.py run

demo-reset:
	python tasks.py demo-reset
