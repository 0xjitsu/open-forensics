.PHONY: reproduce reproduce-json test leaderboard-demo play

reproduce:
	python3 -m v2.reproduce --seed 42 --generations 20 --pop-size 48
	python3 -m unittest discover -s tests -v

reproduce-json:
	@python3 -m v2.reproduce --seed 42 --generations 20 --pop-size 48 --json

play:
	@python3 -m v2.play race

test:
	python3 -m unittest discover -s tests -v

leaderboard-demo:
	python3 -m v2.score_submission --mode detector --module leaderboard.example_detector
	python3 -m v2.score_submission --mode forger --module leaderboard.example_forger

forest:
	python3 -m forest simulate --seed 42 --turns 25
