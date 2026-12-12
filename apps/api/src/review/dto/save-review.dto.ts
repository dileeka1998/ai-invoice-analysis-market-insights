import { Type } from 'class-transformer';
import { ArrayMaxSize, ArrayUnique, IsArray, IsInt, IsString, Length, MaxLength, Min, ValidateNested } from 'class-validator';

class FieldEditDto {
  @IsString()
  @Length(1, 128)
  fieldId!: string;

  @IsString()
  @MaxLength(1000)
  value!: string;
}

class NewReviewRowDto {
  @IsString()
  @MaxLength(1000)
  description!: string;

  @IsString()
  @MaxLength(1000)
  quantity!: string;

  @IsString()
  @MaxLength(1000)
  unitPrice!: string;

  @IsString()
  @MaxLength(1000)
  amount!: string;
}

export class SaveReviewDto {
  @IsInt()
  @Min(0)
  revision!: number;

  @IsArray()
  @ArrayMaxSize(250)
  @ArrayUnique((edit: FieldEditDto | null) => edit?.fieldId)
  @ValidateNested({ each: true })
  @Type(() => FieldEditDto)
  edits!: FieldEditDto[];

  @IsArray()
  @ArrayMaxSize(25)
  @ValidateNested({ each: true })
  @Type(() => NewReviewRowDto)
  newRows!: NewReviewRowDto[];
}
