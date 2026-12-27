import { Equals, IsNumber, IsOptional, IsString, IsUUID, Matches, Max, MaxLength, Min } from 'class-validator';

export class RowParams {
  @IsUUID('4')
  id!: string;

  @Matches(/^[1-9]\d{0,8}$/)
  revision!: string;

  @Matches(/^(0|[1-9]\d{0,8})$/)
  rowId!: string;
}

export interface RowRef {
  id: string;
  revision: number;
  rowId: number;
}

export class AluminiumConfirmation {
  @Equals('primary-unalloyed-aluminium-ingot')
  product!: string;

  @IsNumber({ maxDecimalPlaces: 4 }) @Min(99.7) @Max(100)
  purityPercent!: number;

  @Equals(true)
  marketComparable!: boolean;

  @Equals(true)
  priceBasisComparable!: boolean;

  @IsString() @Matches(/\S/) @MaxLength(500)
  evidence!: string;
}

export class ReleaseQuery {
  @IsOptional() @Matches(/^[a-f0-9]{64}$/)
  commodity?: string;

  @IsOptional() @Matches(/^[a-f0-9]{64}$/)
  fx?: string;
}
