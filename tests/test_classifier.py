from ficsit.classifier import FailureClassifier
from ficsit.models import ValidationResult, ClassifierResult


def test_classify_test_fail():
    classifier = FailureClassifier()
    result = ValidationResult(
        passed=False, validator_name="test",
        message="AssertionError: assert 1 == 2", details={}
    )
    cr = classifier.classify(result)
    assert cr.failure_type == "TEST_FAIL"
    assert cr.confidence >= 0.7


def test_classify_lint_error():
    classifier = FailureClassifier()
    result = ValidationResult(
        passed=False, validator_name="lint",
        message="E302 expected 2 blank lines", details={}
    )
    cr = classifier.classify(result)
    assert cr.failure_type == "LINT_ERROR"
    assert cr.confidence >= 0.7


def test_classify_passed():
    classifier = FailureClassifier()
    result = ValidationResult(
        passed=True, validator_name="test", message="All passed", details={}
    )
    cr = classifier.classify(result)
    assert cr.failure_type == "PASSED"
    assert cr.confidence == 1.0


def test_classify_unknown():
    classifier = FailureClassifier()
    result = ValidationResult(
        passed=False, validator_name="unknown",
        message="something weird happened", details={}
    )
    cr = classifier.classify(result)
    assert cr.failure_type == "UNKNOWN"