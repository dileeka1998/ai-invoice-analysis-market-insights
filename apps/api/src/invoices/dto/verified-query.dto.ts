import { Type } from 'class-transformer';
import { IsDateString, IsIn, IsInt, IsOptional, IsString, Matches, Max, MaxLength, Min } from 'class-validator';

export class VerifiedQuery {
  @Type(() => Number) @IsInt() @Min(1) @Max(1_000_000)
  page = 1;

  @Type(() => Number) @IsIn([5, 10, 25, 50])
  pageSize = 10;

  @IsOptional() @IsString() @MaxLength(200)
  search?: string;

  @IsOptional() @IsString() @MaxLength(1000)
  supplier?: string;

  @IsOptional() @Matches(/^[A-Z]{3}$/)
  currency?: string;

  @IsOptional() @IsIn(['included', 'excluded'])
  eligibility?: 'included' | 'excluded';

  @IsOptional() @Matches(/^\d{4}-\d{2}-\d{2}$/) @IsDateString({ strict: true })
  from?: string;

  @IsOptional() @Matches(/^\d{4}-\d{2}-\d{2}$/) @IsDateString({ strict: true })
  to?: string;
}
