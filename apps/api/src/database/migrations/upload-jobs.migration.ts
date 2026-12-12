import { MigrationInterface, QueryRunner } from 'typeorm';

export class UploadJobs1765584000001 implements MigrationInterface {
  async up(queryRunner: QueryRunner): Promise<void> {
    await queryRunner.query(`CREATE TABLE IF NOT EXISTS upload_jobs (
      id VARCHAR(36) PRIMARY KEY,
      owner_id VARCHAR(36) NOT NULL,
      idempotency_key CHAR(36) NOT NULL,
      filename VARCHAR(200) NOT NULL,
      media_type VARCHAR(32) NOT NULL,
      byte_length INT UNSIGNED NOT NULL,
      sha256 CHAR(64) NOT NULL,
      status VARCHAR(16) NOT NULL,
      created_at DATETIME(3) NOT NULL,
      processing_deadline_at DATETIME(3) NULL,
      failure_reason VARCHAR(200) NULL,
      content LONGBLOB NOT NULL,
      UNIQUE KEY upload_owner_request (owner_id, idempotency_key),
      INDEX upload_owner_date (owner_id, created_at, id),
      CONSTRAINT upload_job_owner FOREIGN KEY (owner_id) REFERENCES users(id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4`);
  }

  async down(queryRunner: QueryRunner): Promise<void> {
    await queryRunner.query('DROP TABLE upload_jobs');
  }
}
