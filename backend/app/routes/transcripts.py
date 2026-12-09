from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.responses import PlainTextResponse
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.transcript import Transcript
from app.schemas import TranscriptIn, TranscriptOut

router = APIRouter(prefix="/api/transcripts", tags=["transcripts"])


def _get_or_404(db: Session, transcript_id: int) -> Transcript:
    item = db.get(Transcript, transcript_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Transcript not found")
    return item


@router.get("", response_model=list[TranscriptOut])
def list_transcripts(q: str | None = None, db: Session = Depends(get_db)):
    query = db.query(Transcript)
    if q:
        like = f"%{q}%"
        query = query.filter(or_(Transcript.title.ilike(like), Transcript.text.ilike(like)))
    return query.order_by(Transcript.created_at.desc()).all()


@router.post("", response_model=TranscriptOut, status_code=201)
def create_transcript(body: TranscriptIn, db: Session = Depends(get_db)):
    item = Transcript(**body.model_dump())
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


@router.get("/{transcript_id}", response_model=TranscriptOut)
def read_transcript(transcript_id: int, db: Session = Depends(get_db)):
    return _get_or_404(db, transcript_id)


@router.put("/{transcript_id}", response_model=TranscriptOut)
def update_transcript(transcript_id: int, body: TranscriptIn, db: Session = Depends(get_db)):
    item = _get_or_404(db, transcript_id)
    for key, value in body.model_dump().items():
        setattr(item, key, value)
    db.commit()
    db.refresh(item)
    return item


@router.delete("/{transcript_id}", status_code=204)
def delete_transcript(transcript_id: int, db: Session = Depends(get_db)):
    db.delete(_get_or_404(db, transcript_id))
    db.commit()
    return Response(status_code=204)


@router.get("/{transcript_id}/export", response_class=PlainTextResponse)
def export_transcript(transcript_id: int, db: Session = Depends(get_db)):
    item = _get_or_404(db, transcript_id)
    headers = {"Content-Disposition": f'attachment; filename="transcript-{item.id}.txt"'}
    return PlainTextResponse(f"{item.title}\n\n{item.text}\n", headers=headers)
