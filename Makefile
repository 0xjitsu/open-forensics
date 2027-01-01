.PHONY: reproduce test leaderboard-demo

reproduce:
	python3 -m v2.reproduce --seed 42 --generations 20 --pop-size 48
	python3 -m unittest discover -s tests -v

test:
	python3 -m unittest discover -s tests -v

leaderboard-demo:
	python3 -m v2.score_submission --mode detector --module leaderboard.example_detector
	python3 -m v2.score_submission --mode forger --module leaderboard.example_forger
