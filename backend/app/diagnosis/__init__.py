"""Code-aware diagnosis: exact mistakes, real values and verified repairs."""

from app.diagnosis.catalogue import MISTAKES
from app.diagnosis.engine import WRONG_OUTPUT, diagnose, make_failure, normalise, repair
from app.diagnosis.models import Diagnosis, Failure, Repair

__all__ = ["MISTAKES", "WRONG_OUTPUT", "diagnose", "make_failure", "normalise", "repair", "Diagnosis", "Failure", "Repair"]
