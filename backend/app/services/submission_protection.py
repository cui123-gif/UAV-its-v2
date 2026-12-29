"""Protect submitted source evidence, including clean images with no detection rows."""
import json
from app.models import Image, ReviewSubmission


def image_in_submission(db, image_id):
    # Scope IDs are indexed; task batches additionally preserve exact evidence IDs.
    if db.query(ReviewSubmission.id).filter_by(scope="image", scope_id=image_id).first():
        return True
    image = db.get(Image, image_id)
    if not image or not image.task_id:
        return False
    for row in db.query(ReviewSubmission.evidence_refs).filter_by(scope="task", scope_id=image.task_id):
        if image_id in json.loads(row[0])["image_ids"]:
            return True
    return False
