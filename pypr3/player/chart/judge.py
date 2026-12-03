from enum import StrEnum

PERFECT_TIME = 0.08
GOOD_TIME = 0.18
BAD_TIME = 0.22

PERFECT_ACC = 1
GOOD_ACC = 0.65
BAD_ACC = 0
MISS_ACC = 0

MAX_SCORE = 1e6
JUDGE_SCORE = MAX_SCORE * 0.9
COMBO_SCORE = MAX_SCORE * 0.1


class Judgement(StrEnum):
    PERFECT = "perfect"
    GOOD = "good"
    BAD = "bad"
    MISS = "miss"


class Judge:
    def __init__(self, note_count: int) -> None:
        self._combo: int = 0
        self._max_combo: int = self._combo
        self._score: float = 0
        self._accuracy: float = 1

        self._perfect_count: int = 0
        self._good_count: int = 0
        self._bad_count: int = 0
        self._miss_count: int = 0

        self._early_count: int = 0
        self._late_count: int = 0

        self._judged_count: int = 0
        self._total_notes: int = note_count

    def _update(self):
        self._max_combo = max(self._combo, self._max_combo)

        weighted_sum = (
            self._perfect_count * PERFECT_ACC
            + self._good_count * GOOD_ACC
            + self._bad_count * BAD_ACC
            + self._miss_count * MISS_ACC
        )

        total_accuracy = weighted_sum / self._total_notes
        self._accuracy = weighted_sum / self._judged_count

        self._score = (
            total_accuracy * JUDGE_SCORE
            + self._max_combo / self._total_notes * COMBO_SCORE
        )

    def _perfect(self):
        self._combo += 1
        self._perfect_count += 1

    def _good(self, delta: float):
        self._combo += 1
        self._good_count += 1

        if delta < 0:
            self._early_count += 1
        else:
            self._late_count += 1

    def _bad(self):
        self._combo = 0
        self._bad_count += 1

    def _miss(self):
        self._combo = 0
        self._miss_count += 1

    def judge(self, delta: float) -> Judgement:
        abs_delta = abs(delta)

        result: Judgement
        if abs_delta <= PERFECT_TIME:
            self._perfect()
            result = Judgement.PERFECT
        elif abs_delta <= GOOD_TIME:
            self._good(delta)
            result = Judgement.GOOD
        elif abs_delta <= BAD_TIME:
            self._bad()
            result = Judgement.BAD
        else:
            self._miss()
            result = Judgement.MISS

        self._judged_count += 1
        self._update()

        return result

    @property
    def score(self) -> float:
        return self._score

    @property
    def combo(self) -> int:
        return self._combo

    @property
    def accuracy(self) -> float:
        return self._accuracy
