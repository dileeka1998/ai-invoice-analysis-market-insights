import { Type } from 'class-transformer';
import { IsIn, IsInt, IsOptional, IsString, Max, MaxLength, Min } from 'class-validator';
import type { PublicJob } from '../mappers/job.mapper';
import type { Pipeline } from '../models/upload-job';
import type { ReviewStatus } from '../../review/models/invoice-review';

export class JobPageDto {
  @Type(() => Number)
  @IsInt()
  @Min(1)
  @Max(1_000_000)
  page = 1;

  @Type(() => Number)
  @IsIn([5, 10, 25, 50])
  pageSize = 5;

  @IsOptional()
  @IsString()
  @MaxLength(200)
  search?: string;

  @IsOptional()
  @IsIn(['queued', 'processing', 'completed', 'failed', 'timed_out'])
  status?: PublicJob['status'];

  @IsOptional()
  @IsIn(['extracted', 'corrected', 'verified'])
  reviewStatus?: ReviewStatus;

  @IsOptional()
  @IsIn(['ocr-rules', 'layoutlmv3', 'ensemble', 'ensemble-plus'])
  pipeline?: Pipeline;
}
