"""Code-aware diagnosis: exact mistakes, real values and verified repairs."""

from app.diagnosis.catalogue import MISTAKES, OPEN_ENDED
from app.diagnosis.engine import WRONG_LABEL, WRONG_OUTPUT, diagnose, make_failure, normalise, repair, right_rows
from app.diagnosis.models import Diagnosis, Failure, Repair

__all__ = ["MISTAKES", "OPEN_ENDED", "WRONG_LABEL", "WRONG_OUTPUT", "diagnose", "make_failure", "normalise", "repair", "right_rows", "Diagnosis", "Failure", "Repair"]
