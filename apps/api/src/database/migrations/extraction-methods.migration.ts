import { MigrationInterface, QueryRunner } from 'typeorm';

export class ExtractionMethods1765584000004 implements MigrationInterface {
  async up(db: QueryRunner): Promise<void> {
    if (!(await db.hasColumn('upload_jobs', 'pipeline'))) {
      await db.query(`ALTER TABLE upload_jobs
        ADD COLUMN pipeline VARCHAR(16) NULL,
        ADD COLUMN compare_methods BOOLEAN NOT NULL DEFAULT FALSE`);
    }
    if (!(await db.hasColumn('extraction_predictions', 'alternatives'))) {
      await db.query('ALTER TABLE extraction_predictions ADD COLUMN alternatives JSON NULL');
    }
  }

  async down(db: QueryRunner): Promise<void> {
    await db.query('ALTER TABLE extraction_predictions DROP COLUMN alternatives');
    await db.query('ALTER TABLE upload_jobs DROP COLUMN pipeline, DROP COLUMN compare_methods');
  }
}
