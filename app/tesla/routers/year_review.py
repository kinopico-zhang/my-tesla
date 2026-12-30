"""年度回顾 API (2026-12-29 新增): /tesla/yearreview/api 下的整卡组与
轨迹线稿。year 缺省 = 本地当年 (可 ?year= 翻往年); 两口都按 (year,
car_id) 作键进程内缓存 10 分钟 —— 短 TTL 防跨年端旧数 (2026-12-29
定案), 往年数据封账后不再变, 命中即真; 轨迹线稿走自有库「走过之路」
几何 (首发版原始点位 JOIN 千万级表挂死, 续批改道)。"""
import time
from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ... import database
from .. import repository
from ..schemas import YearReview

router = APIRouter(prefix="/tesla/yearreview/api")

_CACHE_TTL = 600.0    # 秒
_review_cache: dict[tuple[int, int | None], tuple[float, YearReview]] = {}
_tracks_cache: dict[tuple[int, int | None],
                    tuple[float, list[list[list[float]]]]] = {}


def _default_year() -> int:
    """本地当年 (库内口径同 to_local: UTC 现在换本地年)。"""
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    return repository.to_local(now).year


@router.get("/review")
def get_year_review(year: int | None = None, car_id: int | None = None,
                    db: Session = Depends(database.get_db),
                    own: Session = Depends(database.get_own_db)) -> YearReview:
    """年度回顾整卡组 (故事流一次拉全)。"""
    y = _default_year() if year is None else year
    key = (y, car_id)
    entry = _review_cache.get(key)
    if entry is not None and time.monotonic() - entry[0] < _CACHE_TTL:
        return entry[1]
    review = repository.year_review(db, own, y, car_id)
    _review_cache[key] = (time.monotonic(), review)
    return review


@router.get("/tracks")
def get_year_tracks(year: int | None = None, car_id: int | None = None,
                    db: Session = Depends(database.get_db),
                    own: Session = Depends(database.get_own_db)
                    ) -> list[list[list[float]]]:
    """年度轨迹线稿 (走过之路几何, 每程一笔)。"""
    y = _default_year() if year is None else year
    key = (y, car_id)
    entry = _tracks_cache.get(key)
    if entry is not None and time.monotonic() - entry[0] < _CACHE_TTL:
        return entry[1]
    tracks = repository.year_tracks(db, own, y, car_id)
    _tracks_cache[key] = (time.monotonic(), tracks)
    return tracks
