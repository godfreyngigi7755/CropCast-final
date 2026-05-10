from models.db import SessionLocal, PriceRecord
from sqlalchemy import func

with SessionLocal() as session:
    total = session.query(func.count(PriceRecord.id)).scalar()
    by_crop = session.query(PriceRecord.crop, func.count(PriceRecord.id)).group_by(PriceRecord.crop).all()
    
    print(f'Total price records: {total}')
    print('\nRecords per crop:')
    for crop, count in sorted(by_crop):
        print(f'  {crop:<20}: {count:3} records')
