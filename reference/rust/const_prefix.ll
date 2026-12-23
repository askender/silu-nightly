; ModuleID = "silu_module"
target triple = "arm64-apple-darwin24.6.0"
target datalayout = "e-m:o-p270:32:32-p271:32:32-p272:64:64-i64:64-i128:128-n32:64-S128-Fn32"

declare i32 @"printf"(i8* %".1", ...)

declare i8* @"malloc"(i64 %".1")

declare i8* @"calloc"(i64 %".1", i64 %".2")

declare void @"free"(i8* %".1")

declare void @"llvm.memcpy.p0i8.p0i8.i64"(i8* %".1", i8* %".2", i64 %".3", i1 %".4")

declare void @"llvm.memmove.p0i8.p0i8.i64"(i8* %".1", i8* %".2", i64 %".3", i1 %".4")

declare void @"llvm.memset.p0i8.i64"(i8* %".1", i8 %".2", i64 %".3", i1 %".4")

declare void @"exit"(i32 %".1")

@"__silu_line" = internal global i64 0
define void @"silu_panic"(i8* %".1")
{
entry:
  %".3" = getelementptr [3 x i8], [3 x i8]* @"str._25s", i32 0, i32 0
  %".4" = call i32 (i8*, ...) @"printf"(i8* %".3", i8* %".1")
  %".5" = load i64, i64* @"__silu_line"
  %".6" = icmp sgt i64 %".5", 0
  br i1 %".6", label %"with_line", label %"no_line"
with_line:
  %".8" = getelementptr [12 x i8], [12 x i8]* @"str._20_28line_20_25d_29_0a", i32 0, i32 0
  %".9" = call i32 (i8*, ...) @"printf"(i8* %".8", i64 %".5")
  call void @"exit"(i32 1)
  unreachable
no_line:
  %".12" = getelementptr [2 x i8], [2 x i8]* @"str._0a", i32 0, i32 0
  %".13" = call i32 (i8*, ...) @"printf"(i8* %".12")
  call void @"exit"(i32 1)
  unreachable
}

@"str._25s" = constant [3 x i8] c"%s\00"
@"str._20_28line_20_25d_29_0a" = constant [12 x i8] c" (line %d)\0a\00"
@"str._0a" = constant [2 x i8] c"\0a\00"
define void @"silu_unpack_mismatch"(i64 %".1", i64 %".2")
{
entry:
  %".4" = icmp sgt i64 %".1", %".2"
  br i1 %".4", label %"uk_few", label %"uk_many"
uk_few:
  %".6" = getelementptr [66 x i8], [66 x i8]* @"str.ValueError_3a_20not_20enough_20values_20to_20unpack_20_28expected_20_25lld_2c_20got_20_25lld_29", i32 0, i32 0
  %".7" = call i32 (i8*, ...) @"printf"(i8* %".6", i64 %".1", i64 %".2")
  br label %"uk_done"
uk_many:
  %".9" = getelementptr [54 x i8], [54 x i8]* @"str.ValueError_3a_20too_20many_20values_20to_20unpack_20_28expected_20_25lld_29", i32 0, i32 0
  %".10" = call i32 (i8*, ...) @"printf"(i8* %".9", i64 %".1")
  br label %"uk_done"
uk_done:
  %".12" = load i64, i64* @"__silu_line"
  %".13" = icmp sgt i64 %".12", 0
  br i1 %".13", label %"with_line", label %"no_line"
with_line:
  %".15" = getelementptr [12 x i8], [12 x i8]* @"str._20_28line_20_25d_29_0a", i32 0, i32 0
  %".16" = call i32 (i8*, ...) @"printf"(i8* %".15", i64 %".12")
  call void @"exit"(i32 1)
  unreachable
no_line:
  %".19" = getelementptr [2 x i8], [2 x i8]* @"str._0a", i32 0, i32 0
  %".20" = call i32 (i8*, ...) @"printf"(i8* %".19")
  call void @"exit"(i32 1)
  unreachable
}

@"str.ValueError_3a_20not_20enough_20values_20to_20unpack_20_28expected_20_25lld_2c_20got_20_25lld_29" = constant [66 x i8] c"ValueError: not enough values to unpack (expected %lld, got %lld)\00"
@"str.ValueError_3a_20too_20many_20values_20to_20unpack_20_28expected_20_25lld_29" = constant [54 x i8] c"ValueError: too many values to unpack (expected %lld)\00"
declare i32 @"snprintf"(i8* %".1", i64 %".2", i8* %".3", ...)

declare double @"strtod"(i8* %".1", i8** %".2")

declare i8* @"memchr"(i8* %".1", i32 %".2", i64 %".3")

declare i64 @"strlen"(i8* %".1")

declare i32 @"memcmp"(i8* %".1", i8* %".2", i64 %".3")

declare double @"llvm.floor.f64"(double %".1")

declare {i64, i1} @"llvm.sadd.with.overflow.i64"(i64 %".1", i64 %".2")

declare {i64, i1} @"llvm.ssub.with.overflow.i64"(i64 %".1", i64 %".2")

declare {i64, i1} @"llvm.smul.with.overflow.i64"(i64 %".1", i64 %".2")

define {i32, i8*}* @"create_int"(i64 %".1")
{
entry:
  %".3" = call i8* @"malloc"(i64 16)
  %".4" = bitcast i8* %".3" to {i32, i8*}*
  %".5" = getelementptr {i32, i8*}, {i32, i8*}* %".4", i32 0, i32 0
  store i32 0, i32* %".5"
  %".7" = call i8* @"malloc"(i64 8)
  %".8" = bitcast i8* %".7" to i64*
  store i64 %".1", i64* %".8"
  %".10" = getelementptr {i32, i8*}, {i32, i8*}* %".4", i32 0, i32 1
  store i8* %".7", i8** %".10"
  ret {i32, i8*}* %".4"
}

define {i32, i8*}* @"create_str"(i8* %".1", i32 %".2")
{
entry:
  %".4" = call i8* @"malloc"(i64 16)
  %".5" = bitcast i8* %".4" to {i32, i8*}*
  %".6" = getelementptr {i32, i8*}, {i32, i8*}* %".5", i32 0, i32 0
  store i32 2, i32* %".6"
  %".8" = call i8* @"malloc"(i64 16)
  %".9" = bitcast i8* %".8" to {i32, i8*}*
  %".10" = getelementptr {i32, i8*}, {i32, i8*}* %".9", i32 0, i32 0
  store i32 %".2", i32* %".10"
  %".12" = getelementptr {i32, i8*}, {i32, i8*}* %".9", i32 0, i32 1
  store i8* %".1", i8** %".12"
  %".14" = getelementptr {i32, i8*}, {i32, i8*}* %".5", i32 0, i32 1
  store i8* %".8", i8** %".14"
  ret {i32, i8*}* %".5"
}

@"silu_true_payload" = constant i64 1
@"silu_true" = constant {i32, i8*} {i32 3, i8* bitcast (i64* @"silu_true_payload" to i8*)}
@"silu_false_payload" = constant i64 0
@"silu_false" = constant {i32, i8*} {i32 3, i8* bitcast (i64* @"silu_false_payload" to i8*)}
define {i32, i8*}* @"create_bool"(i1 %".1")
{
entry:
  %".3" = select  i1 %".1", {i32, i8*}* @"silu_true", {i32, i8*}* @"silu_false"
  ret {i32, i8*}* %".3"
}

define {i32, i8*}* @"create_float"(double %".1")
{
entry:
  %".3" = call i8* @"malloc"(i64 16)
  %".4" = bitcast i8* %".3" to {i32, i8*}*
  %".5" = getelementptr {i32, i8*}, {i32, i8*}* %".4", i32 0, i32 0
  store i32 1, i32* %".5"
  %".7" = call i8* @"malloc"(i64 8)
  %".8" = bitcast i8* %".7" to double*
  store double %".1", double* %".8"
  %".10" = getelementptr {i32, i8*}, {i32, i8*}* %".4", i32 0, i32 1
  store i8* %".7", i8** %".10"
  ret {i32, i8*}* %".4"
}

define {i32, i8*}* @"create_list"()
{
entry:
  %".2" = call i8* @"malloc"(i64 16)
  %".3" = bitcast i8* %".2" to {i32, i8*}*
  %".4" = getelementptr {i32, i8*}, {i32, i8*}* %".3", i32 0, i32 0
  store i32 4, i32* %".4"
  %".6" = call i8* @"malloc"(i64 24)
  %".7" = bitcast i8* %".6" to {i64, i64, {i32, i8*}**}*
  %".8" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".7", i32 0, i32 0
  store i64 0, i64* %".8"
  %".10" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".7", i32 0, i32 1
  store i64 0, i64* %".10"
  %".12" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".7", i32 0, i32 2
  store {i32, i8*}** null, {i32, i8*}*** %".12"
  %".14" = getelementptr {i32, i8*}, {i32, i8*}* %".3", i32 0, i32 1
  store i8* %".6", i8** %".14"
  ret {i32, i8*}* %".3"
}

define i8* @"pyobj_type_name"({i32, i8*}* %".1")
{
entry:
  %".3" = icmp eq {i32, i8*}* %".1", null
  br i1 %".3", label %"tn_null", label %"tn_have"
tn_null:
  %".5" = getelementptr [9 x i8], [9 x i8]* @"str.NoneType", i32 0, i32 0
  ret i8* %".5"
tn_have:
  %".7" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 0
  %".8" = load i32, i32* %".7"
  switch i32 %".8", label %"tn_other" [i32 0, label %"tn_int" i32 1, label %"tn_float" i32 2, label %"tn_str" i32 3, label %"tn_bool" i32 4, label %"tn_list" i32 5, label %"tn_dict" i32 6, label %"tn_instance" i32 7, label %"tn_function" i32 8, label %"tn_set" i32 9, label %"tn_tuple"]
tn_other:
  %".30" = getelementptr [7 x i8], [7 x i8]* @"str.object", i32 0, i32 0
  ret i8* %".30"
tn_int:
  %".10" = getelementptr [4 x i8], [4 x i8]* @"str.int", i32 0, i32 0
  ret i8* %".10"
tn_float:
  %".12" = getelementptr [6 x i8], [6 x i8]* @"str.float", i32 0, i32 0
  ret i8* %".12"
tn_str:
  %".14" = getelementptr [4 x i8], [4 x i8]* @"str.str", i32 0, i32 0
  ret i8* %".14"
tn_bool:
  %".16" = getelementptr [5 x i8], [5 x i8]* @"str.bool", i32 0, i32 0
  ret i8* %".16"
tn_list:
  %".18" = getelementptr [5 x i8], [5 x i8]* @"str.list", i32 0, i32 0
  ret i8* %".18"
tn_dict:
  %".20" = getelementptr [5 x i8], [5 x i8]* @"str.dict", i32 0, i32 0
  ret i8* %".20"
tn_instance:
  %".22" = getelementptr [9 x i8], [9 x i8]* @"str.instance", i32 0, i32 0
  ret i8* %".22"
tn_function:
  %".24" = getelementptr [9 x i8], [9 x i8]* @"str.function", i32 0, i32 0
  ret i8* %".24"
tn_set:
  %".26" = getelementptr [4 x i8], [4 x i8]* @"str.set", i32 0, i32 0
  ret i8* %".26"
tn_tuple:
  %".28" = getelementptr [6 x i8], [6 x i8]* @"str.tuple", i32 0, i32 0
  ret i8* %".28"
}

@"str.NoneType" = constant [9 x i8] c"NoneType\00"
@"str.int" = constant [4 x i8] c"int\00"
@"str.float" = constant [6 x i8] c"float\00"
@"str.str" = constant [4 x i8] c"str\00"
@"str.bool" = constant [5 x i8] c"bool\00"
@"str.list" = constant [5 x i8] c"list\00"
@"str.dict" = constant [5 x i8] c"dict\00"
@"str.instance" = constant [9 x i8] c"instance\00"
@"str.function" = constant [9 x i8] c"function\00"
@"str.set" = constant [4 x i8] c"set\00"
@"str.tuple" = constant [6 x i8] c"tuple\00"
@"str.object" = constant [7 x i8] c"object\00"
define void @"pyobj_panic_fmt"({i32, i8*}* %".1", i8* %".2", i8* %".3")
{
entry:
  %".5" = call i8* @"pyobj_type_name"({i32, i8*}* %".1")
  %".6" = call i8* @"malloc"(i64 192)
  %".7" = call i32 (i8*, i64, i8*, ...) @"snprintf"(i8* %".6", i64 192, i8* %".2", i8* %".5", i8* %".3")
  call void @"silu_panic"(i8* %".6")
  unreachable
}

define {i32, i8*}* @"pyobj_add"({i32, i8*}* %".1", {i32, i8*}* %".2")
{
entry:
  %".4" = icmp eq {i32, i8*}* %".1", null
  %".5" = icmp eq {i32, i8*}* %".2", null
  %".6" = or i1 %".4", %".5"
  br i1 %".6", label %"error", label %"have"
float_check:
  %".24" = icmp eq i32 %".10", 1
  %".25" = icmp eq i32 %".11", 1
  %".26" = or i1 %".24", %".25"
  br i1 %".26", label %"float_add", label %"int_add"
str_check:
  %".70" = icmp eq i32 %".10", 2
  %".71" = icmp eq i32 %".11", 2
  %".72" = and i1 %".70", %".71"
  br i1 %".72", label %"str_concat", label %"list_check"
str_concat:
  %".127" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".128" = load i8*, i8** %".127"
  %".129" = bitcast i8* %".128" to {i32, i8*}*
  %".130" = getelementptr {i32, i8*}, {i32, i8*}* %".129", i32 0, i32 0
  %".131" = load i32, i32* %".130"
  %".132" = getelementptr {i32, i8*}, {i32, i8*}* %".129", i32 0, i32 1
  %".133" = load i8*, i8** %".132"
  %".134" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 1
  %".135" = load i8*, i8** %".134"
  %".136" = bitcast i8* %".135" to {i32, i8*}*
  %".137" = getelementptr {i32, i8*}, {i32, i8*}* %".136", i32 0, i32 0
  %".138" = load i32, i32* %".137"
  %".139" = getelementptr {i32, i8*}, {i32, i8*}* %".136", i32 0, i32 1
  %".140" = load i8*, i8** %".139"
  %".141" = zext i32 %".131" to i64
  %".142" = zext i32 %".138" to i64
  %".143" = add i64 %".141", %".142"
  %".144" = add i64 %".143", 1
  %".145" = call i8* @"malloc"(i64 %".144")
  call void @"llvm.memcpy.p0i8.p0i8.i64"(i8* %".145", i8* %".133", i64 %".141", i1 0)
  %".147" = getelementptr i8, i8* %".145", i64 %".141"
  call void @"llvm.memcpy.p0i8.p0i8.i64"(i8* %".147", i8* %".140", i64 %".142", i1 0)
  %".149" = getelementptr i8, i8* %".145", i64 %".143"
  store i8 0, i8* %".149"
  %".151" = trunc i64 %".143" to i32
  %".152" = call {i32, i8*}* @"create_str"(i8* %".145", i32 %".151")
  ret {i32, i8*}* %".152"
error:
  %".154" = getelementptr [60 x i8], [60 x i8]* @"str.TypeError_3a_20unsupported_20operand_20type_28s_29_20for_20_2b_3a_20_27_25s_27_20and_20_27_25s_27", i32 0, i32 0
  %".155" = call i8* @"pyobj_type_name"({i32, i8*}* %".2")
  call void @"pyobj_panic_fmt"({i32, i8*}* %".1", i8* %".154", i8* %".155")
  unreachable
have:
  %".8" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 0
  %".9" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 0
  %".10" = load i32, i32* %".8"
  %".11" = load i32, i32* %".9"
  %".12" = icmp eq i32 %".10", 0
  %".13" = icmp eq i32 %".10", 1
  %".14" = icmp eq i32 %".10", 3
  %".15" = or i1 %".13", %".14"
  %".16" = or i1 %".12", %".15"
  %".17" = icmp eq i32 %".11", 0
  %".18" = icmp eq i32 %".11", 1
  %".19" = icmp eq i32 %".11", 3
  %".20" = or i1 %".18", %".19"
  %".21" = or i1 %".17", %".20"
  %".22" = and i1 %".16", %".21"
  br i1 %".22", label %"float_check", label %"str_check"
int_add:
  %".53" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".54" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 1
  %".55" = load i8*, i8** %".53"
  %".56" = load i8*, i8** %".54"
  %".57" = bitcast i8* %".55" to i64*
  %".58" = bitcast i8* %".56" to i64*
  %".59" = load i64, i64* %".57"
  %".60" = load i64, i64* %".58"
  %".61" = call {i64, i1} @"llvm.sadd.with.overflow.i64"(i64 %".59", i64 %".60")
  %".62" = extractvalue {i64, i1} %".61", 0
  %".63" = extractvalue {i64, i1} %".61", 1
  br i1 %".63", label %"overflow", label %"success"
float_add:
  %".28" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".29" = load i8*, i8** %".28"
  %".30" = bitcast i8* %".29" to double*
  %".31" = load double, double* %".30"
  %".32" = bitcast i8* %".29" to i64*
  %".33" = load i64, i64* %".32"
  %".34" = sitofp i64 %".33" to double
  %".35" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 0
  %".36" = load i32, i32* %".35"
  %".37" = icmp eq i32 %".36", 1
  %".38" = select  i1 %".37", double %".31", double %".34"
  %".39" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 1
  %".40" = load i8*, i8** %".39"
  %".41" = bitcast i8* %".40" to double*
  %".42" = load double, double* %".41"
  %".43" = bitcast i8* %".40" to i64*
  %".44" = load i64, i64* %".43"
  %".45" = sitofp i64 %".44" to double
  %".46" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 0
  %".47" = load i32, i32* %".46"
  %".48" = icmp eq i32 %".47", 1
  %".49" = select  i1 %".48", double %".42", double %".45"
  %".50" = fadd double %".38", %".49"
  %".51" = call {i32, i8*}* @"create_float"(double %".50")
  ret {i32, i8*}* %".51"
overflow:
  %".65" = getelementptr [36 x i8], [36 x i8]* @"str.Error_3a_20Integer_20overflow_20in_20addition", i32 0, i32 0
  call void @"silu_panic"(i8* %".65")
  unreachable
success:
  %".68" = call {i32, i8*}* @"create_int"(i64 %".62")
  ret {i32, i8*}* %".68"
list_check:
  %".74" = icmp eq i32 %".10", %".11"
  %".75" = icmp eq i32 %".10", 4
  %".76" = icmp eq i32 %".10", 9
  %".77" = or i1 %".75", %".76"
  %".78" = and i1 %".74", %".77"
  br i1 %".78", label %"list_concat", label %"error"
list_concat:
  %".80" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".81" = load i8*, i8** %".80"
  %".82" = bitcast i8* %".81" to {i64, i64, {i32, i8*}**}*
  %".83" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 1
  %".84" = load i8*, i8** %".83"
  %".85" = bitcast i8* %".84" to {i64, i64, {i32, i8*}**}*
  %".86" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".82", i32 0, i32 0
  %".87" = load i64, i64* %".86"
  %".88" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".85", i32 0, i32 0
  %".89" = load i64, i64* %".88"
  %".90" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".82", i32 0, i32 2
  %".91" = load {i32, i8*}**, {i32, i8*}*** %".90"
  %".92" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".85", i32 0, i32 2
  %".93" = load {i32, i8*}**, {i32, i8*}*** %".92"
  %".94" = add i64 %".87", %".89"
  %".95" = call {i32, i8*}* @"create_list"()
  %".96" = getelementptr {i32, i8*}, {i32, i8*}* %".95", i32 0, i32 1
  %".97" = load i8*, i8** %".96"
  %".98" = bitcast i8* %".97" to {i64, i64, {i32, i8*}**}*
  %".99" = mul i64 %".94", 8
  %".100" = call i8* @"malloc"(i64 %".99")
  %".101" = icmp sgt i64 %".87", 0
  br i1 %".101", label %"concat_copy_left", label %"concat_after_left"
concat_copy_left:
  %".103" = bitcast {i32, i8*}** %".91" to i8*
  %".104" = mul i64 %".87", 8
  call void @"llvm.memcpy.p0i8.p0i8.i64"(i8* %".100", i8* %".103", i64 %".104", i1 0)
  br label %"concat_after_left"
concat_after_left:
  %".107" = icmp sgt i64 %".89", 0
  br i1 %".107", label %"concat_copy_right", label %"concat_after_right"
concat_copy_right:
  %".109" = mul i64 %".87", 8
  %".110" = getelementptr i8, i8* %".100", i64 %".109"
  %".111" = bitcast {i32, i8*}** %".93" to i8*
  %".112" = mul i64 %".89", 8
  call void @"llvm.memcpy.p0i8.p0i8.i64"(i8* %".110", i8* %".111", i64 %".112", i1 0)
  br label %"concat_after_right"
concat_after_right:
  %".115" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".98", i32 0, i32 0
  store i64 %".94", i64* %".115"
  %".117" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".98", i32 0, i32 1
  store i64 %".94", i64* %".117"
  %".119" = bitcast i8* %".100" to {i32, i8*}**
  %".120" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".98", i32 0, i32 2
  store {i32, i8*}** %".119", {i32, i8*}*** %".120"
  %".122" = icmp eq i32 %".10", 9
  %".123" = select  i1 %".122", i32 9, i32 4
  %".124" = getelementptr {i32, i8*}, {i32, i8*}* %".95", i32 0, i32 0
  store i32 %".123", i32* %".124"
  ret {i32, i8*}* %".95"
}

@"str.Error_3a_20Integer_20overflow_20in_20addition" = constant [36 x i8] c"Error: Integer overflow in addition\00"
@"str.TypeError_3a_20unsupported_20operand_20type_28s_29_20for_20_2b_3a_20_27_25s_27_20and_20_27_25s_27" = constant [60 x i8] c"TypeError: unsupported operand type(s) for +: '%s' and '%s'\00"
define {i32, i8*}* @"str_repeat"({i32, i8*}* %".1", {i32, i8*}* %".2")
{
entry:
  %".4" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".5" = load i8*, i8** %".4"
  %".6" = bitcast i8* %".5" to {i32, i8*}*
  %".7" = getelementptr {i32, i8*}, {i32, i8*}* %".6", i32 0, i32 0
  %".8" = load i32, i32* %".7"
  %".9" = getelementptr {i32, i8*}, {i32, i8*}* %".6", i32 0, i32 1
  %".10" = load i8*, i8** %".9"
  %".11" = sext i32 %".8" to i64
  %".12" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 1
  %".13" = load i8*, i8** %".12"
  %".14" = bitcast i8* %".13" to i64*
  %".15" = load i64, i64* %".14"
  %".16" = icmp slt i64 %".15", 0
  %".17" = select  i1 %".16", i64 0, i64 %".15"
  %".18" = mul i64 %".11", %".17"
  %".19" = add i64 %".18", 1
  %".20" = call i8* @"malloc"(i64 %".19")
  %"rep_i" = alloca i64
  store i64 0, i64* %"rep_i"
  br label %"rep_cond"
rep_cond:
  %".23" = load i64, i64* %"rep_i"
  %".24" = icmp slt i64 %".23", %".17"
  br i1 %".24", label %"rep_body", label %"rep_done"
rep_body:
  %".26" = load i64, i64* %"rep_i"
  %".27" = mul i64 %".26", %".11"
  %".28" = getelementptr i8, i8* %".20", i64 %".27"
  call void @"llvm.memcpy.p0i8.p0i8.i64"(i8* %".28", i8* %".10", i64 %".11", i1 0)
  %".30" = load i64, i64* %"rep_i"
  %".31" = add i64 %".30", 1
  store i64 %".31", i64* %"rep_i"
  br label %"rep_cond"
rep_done:
  %".34" = getelementptr i8, i8* %".20", i64 %".18"
  store i8 0, i8* %".34"
  %".36" = trunc i64 %".18" to i32
  %".37" = call {i32, i8*}* @"create_str"(i8* %".20", i32 %".36")
  ret {i32, i8*}* %".37"
}

define {i32, i8*}* @"list_repeat"({i32, i8*}* %".1", {i32, i8*}* %".2")
{
entry:
  %".4" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".5" = load i8*, i8** %".4"
  %".6" = bitcast i8* %".5" to {i64, i64, {i32, i8*}**}*
  %".7" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".6", i32 0, i32 0
  %".8" = load i64, i64* %".7"
  %".9" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".6", i32 0, i32 2
  %".10" = load {i32, i8*}**, {i32, i8*}*** %".9"
  %".11" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 1
  %".12" = load i8*, i8** %".11"
  %".13" = bitcast i8* %".12" to i64*
  %".14" = load i64, i64* %".13"
  %".15" = icmp slt i64 %".14", 0
  %".16" = select  i1 %".15", i64 0, i64 %".14"
  %".17" = mul i64 %".8", %".16"
  %".18" = mul i64 %".17", 8
  %".19" = call i8* @"malloc"(i64 %".18")
  %"lrep_i" = alloca i64
  store i64 0, i64* %"lrep_i"
  br label %"lrep_cond"
lrep_cond:
  %".22" = load i64, i64* %"lrep_i"
  %".23" = icmp slt i64 %".22", %".16"
  br i1 %".23", label %"lrep_body", label %"lrep_done"
lrep_body:
  %".25" = load i64, i64* %"lrep_i"
  %".26" = mul i64 %".25", %".8"
  %".27" = bitcast i8* %".19" to {i32, i8*}**
  %".28" = getelementptr {i32, i8*}*, {i32, i8*}** %".27", i64 %".26"
  %".29" = bitcast {i32, i8*}** %".28" to i8*
  %".30" = bitcast {i32, i8*}** %".10" to i8*
  %".31" = mul i64 %".8", 8
  call void @"llvm.memcpy.p0i8.p0i8.i64"(i8* %".29", i8* %".30", i64 %".31", i1 0)
  %".33" = load i64, i64* %"lrep_i"
  %".34" = add i64 %".33", 1
  store i64 %".34", i64* %"lrep_i"
  br label %"lrep_cond"
lrep_done:
  %".37" = call i8* @"malloc"(i64 16)
  %".38" = bitcast i8* %".37" to {i32, i8*}*
  %".39" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 0
  %".40" = load i32, i32* %".39"
  %".41" = icmp eq i32 %".40", 9
  %".42" = select  i1 %".41", i32 9, i32 4
  %".43" = getelementptr {i32, i8*}, {i32, i8*}* %".38", i32 0, i32 0
  store i32 %".42", i32* %".43"
  %".45" = call i8* @"malloc"(i64 24)
  %".46" = bitcast i8* %".45" to {i64, i64, {i32, i8*}**}*
  %".47" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".46", i32 0, i32 0
  store i64 %".17", i64* %".47"
  %".49" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".46", i32 0, i32 1
  store i64 %".17", i64* %".49"
  %".51" = bitcast i8* %".19" to {i32, i8*}**
  %".52" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".46", i32 0, i32 2
  store {i32, i8*}** %".51", {i32, i8*}*** %".52"
  %".54" = getelementptr {i32, i8*}, {i32, i8*}* %".38", i32 0, i32 1
  store i8* %".45", i8** %".54"
  ret {i32, i8*}* %".38"
}

define {i32, i8*}* @"pyobj_sub"({i32, i8*}* %".1", {i32, i8*}* %".2")
{
entry:
  %".4" = icmp eq {i32, i8*}* %".1", null
  %".5" = icmp eq {i32, i8*}* %".2", null
  %".6" = or i1 %".4", %".5"
  br i1 %".6", label %"error", label %"have"
num_check:
  %".24" = icmp eq i32 %".9", 1
  %".25" = icmp eq i32 %".11", 1
  %".26" = or i1 %".24", %".25"
  br i1 %".26", label %"float_op", label %"int_op"
float_op:
  %".28" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".29" = load i8*, i8** %".28"
  %".30" = bitcast i8* %".29" to double*
  %".31" = load double, double* %".30"
  %".32" = bitcast i8* %".29" to i64*
  %".33" = load i64, i64* %".32"
  %".34" = sitofp i64 %".33" to double
  %".35" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 0
  %".36" = load i32, i32* %".35"
  %".37" = icmp eq i32 %".36", 1
  %".38" = select  i1 %".37", double %".31", double %".34"
  %".39" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 1
  %".40" = load i8*, i8** %".39"
  %".41" = bitcast i8* %".40" to double*
  %".42" = load double, double* %".41"
  %".43" = bitcast i8* %".40" to i64*
  %".44" = load i64, i64* %".43"
  %".45" = sitofp i64 %".44" to double
  %".46" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 0
  %".47" = load i32, i32* %".46"
  %".48" = icmp eq i32 %".47", 1
  %".49" = select  i1 %".48", double %".42", double %".45"
  %".50" = fsub double %".38", %".49"
  %".51" = call {i32, i8*}* @"create_float"(double %".50")
  ret {i32, i8*}* %".51"
int_op:
  %".53" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".54" = load i8*, i8** %".53"
  %".55" = bitcast i8* %".54" to i64*
  %".56" = load i64, i64* %".55"
  %".57" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 1
  %".58" = load i8*, i8** %".57"
  %".59" = bitcast i8* %".58" to i64*
  %".60" = load i64, i64* %".59"
  %".61" = call {i64, i1} @"llvm.ssub.with.overflow.i64"(i64 %".56", i64 %".60")
  %".62" = extractvalue {i64, i1} %".61", 0
  %".63" = extractvalue {i64, i1} %".61", 1
  br i1 %".63", label %"int_overflow", label %"int_no_overflow"
error:
  %".70" = getelementptr [60 x i8], [60 x i8]* @"str.TypeError_3a_20unsupported_20operand_20type_28s_29_20for_20_2d_3a_20_27_25s_27_20and_20_27_25s_27", i32 0, i32 0
  %".71" = call i8* @"pyobj_type_name"({i32, i8*}* %".2")
  call void @"pyobj_panic_fmt"({i32, i8*}* %".1", i8* %".70", i8* %".71")
  unreachable
have:
  %".8" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 0
  %".9" = load i32, i32* %".8"
  %".10" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 0
  %".11" = load i32, i32* %".10"
  %".12" = icmp eq i32 %".9", 0
  %".13" = icmp eq i32 %".9", 1
  %".14" = icmp eq i32 %".9", 3
  %".15" = or i1 %".13", %".14"
  %".16" = or i1 %".12", %".15"
  %".17" = icmp eq i32 %".11", 0
  %".18" = icmp eq i32 %".11", 1
  %".19" = icmp eq i32 %".11", 3
  %".20" = or i1 %".18", %".19"
  %".21" = or i1 %".17", %".20"
  %".22" = and i1 %".16", %".21"
  br i1 %".22", label %"num_check", label %"error"
int_overflow:
  %".65" = getelementptr [39 x i8], [39 x i8]* @"str.OverflowError_3a_20integer_20overflow_20in_20sub", i32 0, i32 0
  call void @"silu_panic"(i8* %".65")
  unreachable
int_no_overflow:
  %".68" = call {i32, i8*}* @"create_int"(i64 %".62")
  ret {i32, i8*}* %".68"
}

@"str.OverflowError_3a_20integer_20overflow_20in_20sub" = constant [39 x i8] c"OverflowError: integer overflow in sub\00"
@"str.TypeError_3a_20unsupported_20operand_20type_28s_29_20for_20_2d_3a_20_27_25s_27_20and_20_27_25s_27" = constant [60 x i8] c"TypeError: unsupported operand type(s) for -: '%s' and '%s'\00"
define {i32, i8*}* @"pyobj_mul"({i32, i8*}* %".1", {i32, i8*}* %".2")
{
entry:
  %".4" = icmp eq {i32, i8*}* %".1", null
  %".5" = icmp eq {i32, i8*}* %".2", null
  %".6" = or i1 %".4", %".5"
  br i1 %".6", label %"error", label %"have"
num_check:
  %".72" = icmp eq i32 %".9", 1
  %".73" = icmp eq i32 %".11", 1
  %".74" = or i1 %".72", %".73"
  br i1 %".74", label %"float_op", label %"int_op"
float_op:
  %".76" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".77" = load i8*, i8** %".76"
  %".78" = bitcast i8* %".77" to double*
  %".79" = load double, double* %".78"
  %".80" = bitcast i8* %".77" to i64*
  %".81" = load i64, i64* %".80"
  %".82" = sitofp i64 %".81" to double
  %".83" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 0
  %".84" = load i32, i32* %".83"
  %".85" = icmp eq i32 %".84", 1
  %".86" = select  i1 %".85", double %".79", double %".82"
  %".87" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 1
  %".88" = load i8*, i8** %".87"
  %".89" = bitcast i8* %".88" to double*
  %".90" = load double, double* %".89"
  %".91" = bitcast i8* %".88" to i64*
  %".92" = load i64, i64* %".91"
  %".93" = sitofp i64 %".92" to double
  %".94" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 0
  %".95" = load i32, i32* %".94"
  %".96" = icmp eq i32 %".95", 1
  %".97" = select  i1 %".96", double %".90", double %".93"
  %".98" = fmul double %".86", %".97"
  %".99" = call {i32, i8*}* @"create_float"(double %".98")
  ret {i32, i8*}* %".99"
int_op:
  %".101" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".102" = load i8*, i8** %".101"
  %".103" = bitcast i8* %".102" to i64*
  %".104" = load i64, i64* %".103"
  %".105" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 1
  %".106" = load i8*, i8** %".105"
  %".107" = bitcast i8* %".106" to i64*
  %".108" = load i64, i64* %".107"
  %".109" = call {i64, i1} @"llvm.smul.with.overflow.i64"(i64 %".104", i64 %".108")
  %".110" = extractvalue {i64, i1} %".109", 0
  %".111" = extractvalue {i64, i1} %".109", 1
  br i1 %".111", label %"int_overflow", label %"int_no_overflow"
str_op:
  %".35" = icmp eq i32 %".9", 2
  %".36" = select  i1 %".35", {i32, i8*}* %".1", {i32, i8*}* %".2"
  %".37" = select  i1 %".35", {i32, i8*}* %".2", {i32, i8*}* %".1"
  %".38" = call {i32, i8*}* @"str_repeat"({i32, i8*}* %".36", {i32, i8*}* %".37")
  ret {i32, i8*}* %".38"
error:
  %".118" = getelementptr [60 x i8], [60 x i8]* @"str.TypeError_3a_20unsupported_20operand_20type_28s_29_20for_20_2a_3a_20_27_25s_27_20and_20_27_25s_27", i32 0, i32 0
  %".119" = call i8* @"pyobj_type_name"({i32, i8*}* %".2")
  call void @"pyobj_panic_fmt"({i32, i8*}* %".1", i8* %".118", i8* %".119")
  unreachable
have:
  %".8" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 0
  %".9" = load i32, i32* %".8"
  %".10" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 0
  %".11" = load i32, i32* %".10"
  %".12" = icmp eq i32 %".9", 0
  %".13" = icmp eq i32 %".9", 1
  %".14" = icmp eq i32 %".9", 3
  %".15" = or i1 %".13", %".14"
  %".16" = or i1 %".12", %".15"
  %".17" = icmp eq i32 %".11", 0
  %".18" = icmp eq i32 %".11", 1
  %".19" = icmp eq i32 %".11", 3
  %".20" = or i1 %".18", %".19"
  %".21" = or i1 %".17", %".20"
  %".22" = and i1 %".16", %".21"
  %".23" = icmp eq i32 %".9", 2
  %".24" = icmp eq i32 %".11", 0
  %".25" = icmp eq i32 %".11", 3
  %".26" = or i1 %".24", %".25"
  %".27" = and i1 %".23", %".26"
  %".28" = icmp eq i32 %".11", 2
  %".29" = icmp eq i32 %".9", 0
  %".30" = icmp eq i32 %".9", 3
  %".31" = or i1 %".29", %".30"
  %".32" = and i1 %".28", %".31"
  %".33" = or i1 %".27", %".32"
  br i1 %".33", label %"str_op", label %"str_gate"
str_gate:
  %".40" = icmp eq i32 %".9", 4
  %".41" = icmp eq i32 %".11", 0
  %".42" = icmp eq i32 %".11", 3
  %".43" = or i1 %".41", %".42"
  %".44" = and i1 %".40", %".43"
  %".45" = icmp eq i32 %".11", 4
  %".46" = icmp eq i32 %".9", 0
  %".47" = icmp eq i32 %".9", 3
  %".48" = or i1 %".46", %".47"
  %".49" = and i1 %".45", %".48"
  %".50" = or i1 %".44", %".49"
  %".51" = icmp eq i32 %".9", 9
  %".52" = icmp eq i32 %".11", 0
  %".53" = icmp eq i32 %".11", 3
  %".54" = or i1 %".52", %".53"
  %".55" = and i1 %".51", %".54"
  %".56" = icmp eq i32 %".11", 9
  %".57" = icmp eq i32 %".9", 0
  %".58" = icmp eq i32 %".9", 3
  %".59" = or i1 %".57", %".58"
  %".60" = and i1 %".56", %".59"
  %".61" = or i1 %".55", %".60"
  %".62" = or i1 %".50", %".61"
  br i1 %".62", label %"list_op", label %"list_gate"
list_op:
  %".64" = icmp eq i32 %".9", 4
  %".65" = icmp eq i32 %".9", 9
  %".66" = or i1 %".64", %".65"
  %".67" = select  i1 %".66", {i32, i8*}* %".1", {i32, i8*}* %".2"
  %".68" = select  i1 %".66", {i32, i8*}* %".2", {i32, i8*}* %".1"
  %".69" = call {i32, i8*}* @"list_repeat"({i32, i8*}* %".67", {i32, i8*}* %".68")
  ret {i32, i8*}* %".69"
list_gate:
  br i1 %".22", label %"num_check", label %"error"
int_overflow:
  %".113" = getelementptr [39 x i8], [39 x i8]* @"str.OverflowError_3a_20integer_20overflow_20in_20mul", i32 0, i32 0
  call void @"silu_panic"(i8* %".113")
  unreachable
int_no_overflow:
  %".116" = call {i32, i8*}* @"create_int"(i64 %".110")
  ret {i32, i8*}* %".116"
}

@"str.OverflowError_3a_20integer_20overflow_20in_20mul" = constant [39 x i8] c"OverflowError: integer overflow in mul\00"
@"str.TypeError_3a_20unsupported_20operand_20type_28s_29_20for_20_2a_3a_20_27_25s_27_20and_20_27_25s_27" = constant [60 x i8] c"TypeError: unsupported operand type(s) for *: '%s' and '%s'\00"
define {i32, i8*}* @"pyobj_truediv"({i32, i8*}* %".1", {i32, i8*}* %".2")
{
entry:
  %".4" = icmp eq {i32, i8*}* %".1", null
  %".5" = icmp eq {i32, i8*}* %".2", null
  %".6" = or i1 %".4", %".5"
  br i1 %".6", label %"error", label %"have"
num_check:
  %".24" = icmp eq i32 %".9", 1
  %".25" = icmp eq i32 %".11", 1
  %".26" = or i1 %".24", %".25"
  br label %"float_op"
float_op:
  %".28" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".29" = load i8*, i8** %".28"
  %".30" = bitcast i8* %".29" to double*
  %".31" = load double, double* %".30"
  %".32" = bitcast i8* %".29" to i64*
  %".33" = load i64, i64* %".32"
  %".34" = sitofp i64 %".33" to double
  %".35" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 0
  %".36" = load i32, i32* %".35"
  %".37" = icmp eq i32 %".36", 1
  %".38" = select  i1 %".37", double %".31", double %".34"
  %".39" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 1
  %".40" = load i8*, i8** %".39"
  %".41" = bitcast i8* %".40" to double*
  %".42" = load double, double* %".41"
  %".43" = bitcast i8* %".40" to i64*
  %".44" = load i64, i64* %".43"
  %".45" = sitofp i64 %".44" to double
  %".46" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 0
  %".47" = load i32, i32* %".46"
  %".48" = icmp eq i32 %".47", 1
  %".49" = select  i1 %".48", double %".42", double %".45"
  %".50" = fcmp oeq double %".49",              0x0
  br i1 %".50", label %"float_zero", label %"float_ok"
error:
  %".58" = getelementptr [60 x i8], [60 x i8]* @"str.TypeError_3a_20unsupported_20operand_20type_28s_29_20for_20_2f_3a_20_27_25s_27_20and_20_27_25s_27", i32 0, i32 0
  %".59" = call i8* @"pyobj_type_name"({i32, i8*}* %".2")
  call void @"pyobj_panic_fmt"({i32, i8*}* %".1", i8* %".58", i8* %".59")
  unreachable
have:
  %".8" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 0
  %".9" = load i32, i32* %".8"
  %".10" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 0
  %".11" = load i32, i32* %".10"
  %".12" = icmp eq i32 %".9", 0
  %".13" = icmp eq i32 %".9", 1
  %".14" = icmp eq i32 %".9", 3
  %".15" = or i1 %".13", %".14"
  %".16" = or i1 %".12", %".15"
  %".17" = icmp eq i32 %".11", 0
  %".18" = icmp eq i32 %".11", 1
  %".19" = icmp eq i32 %".11", 3
  %".20" = or i1 %".18", %".19"
  %".21" = or i1 %".17", %".20"
  %".22" = and i1 %".16", %".21"
  br i1 %".22", label %"num_check", label %"error"
float_zero:
  %".52" = getelementptr [36 x i8], [36 x i8]* @"str.ZeroDivisionError_3a_20division_20by_20zero", i32 0, i32 0
  call void @"silu_panic"(i8* %".52")
  unreachable
float_ok:
  %".55" = fdiv double %".38", %".49"
  %".56" = call {i32, i8*}* @"create_float"(double %".55")
  ret {i32, i8*}* %".56"
}

@"str.ZeroDivisionError_3a_20division_20by_20zero" = constant [36 x i8] c"ZeroDivisionError: division by zero\00"
@"str.TypeError_3a_20unsupported_20operand_20type_28s_29_20for_20_2f_3a_20_27_25s_27_20and_20_27_25s_27" = constant [60 x i8] c"TypeError: unsupported operand type(s) for /: '%s' and '%s'\00"
define {i32, i8*}* @"pyobj_floordiv"({i32, i8*}* %".1", {i32, i8*}* %".2")
{
entry:
  %".4" = icmp eq {i32, i8*}* %".1", null
  %".5" = icmp eq {i32, i8*}* %".2", null
  %".6" = or i1 %".4", %".5"
  br i1 %".6", label %"error", label %"have"
num_check:
  %".24" = icmp eq i32 %".9", 1
  %".25" = icmp eq i32 %".11", 1
  %".26" = or i1 %".24", %".25"
  br i1 %".26", label %"float_op", label %"int_op"
float_op:
  %".28" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".29" = load i8*, i8** %".28"
  %".30" = bitcast i8* %".29" to double*
  %".31" = load double, double* %".30"
  %".32" = bitcast i8* %".29" to i64*
  %".33" = load i64, i64* %".32"
  %".34" = sitofp i64 %".33" to double
  %".35" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 0
  %".36" = load i32, i32* %".35"
  %".37" = icmp eq i32 %".36", 1
  %".38" = select  i1 %".37", double %".31", double %".34"
  %".39" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 1
  %".40" = load i8*, i8** %".39"
  %".41" = bitcast i8* %".40" to double*
  %".42" = load double, double* %".41"
  %".43" = bitcast i8* %".40" to i64*
  %".44" = load i64, i64* %".43"
  %".45" = sitofp i64 %".44" to double
  %".46" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 0
  %".47" = load i32, i32* %".46"
  %".48" = icmp eq i32 %".47", 1
  %".49" = select  i1 %".48", double %".42", double %".45"
  %".50" = fcmp oeq double %".49",              0x0
  br i1 %".50", label %"float_zero", label %"float_ok"
int_op:
  %".59" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".60" = load i8*, i8** %".59"
  %".61" = bitcast i8* %".60" to i64*
  %".62" = load i64, i64* %".61"
  %".63" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 1
  %".64" = load i8*, i8** %".63"
  %".65" = bitcast i8* %".64" to i64*
  %".66" = load i64, i64* %".65"
  %".67" = icmp eq i64 %".66", 0
  br i1 %".67", label %"int_zero", label %"int_ok"
error:
  %".90" = getelementptr [61 x i8], [61 x i8]* @"str.TypeError_3a_20unsupported_20operand_20type_28s_29_20for_20_2f_2f_3a_20_27_25s_27_20and_20_27_25s_27", i32 0, i32 0
  %".91" = call i8* @"pyobj_type_name"({i32, i8*}* %".2")
  call void @"pyobj_panic_fmt"({i32, i8*}* %".1", i8* %".90", i8* %".91")
  unreachable
have:
  %".8" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 0
  %".9" = load i32, i32* %".8"
  %".10" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 0
  %".11" = load i32, i32* %".10"
  %".12" = icmp eq i32 %".9", 0
  %".13" = icmp eq i32 %".9", 1
  %".14" = icmp eq i32 %".9", 3
  %".15" = or i1 %".13", %".14"
  %".16" = or i1 %".12", %".15"
  %".17" = icmp eq i32 %".11", 0
  %".18" = icmp eq i32 %".11", 1
  %".19" = icmp eq i32 %".11", 3
  %".20" = or i1 %".18", %".19"
  %".21" = or i1 %".17", %".20"
  %".22" = and i1 %".16", %".21"
  br i1 %".22", label %"num_check", label %"error"
float_zero:
  %".52" = getelementptr [36 x i8], [36 x i8]* @"str.ZeroDivisionError_3a_20division_20by_20zero", i32 0, i32 0
  call void @"silu_panic"(i8* %".52")
  unreachable
float_ok:
  %".55" = fdiv double %".38", %".49"
  %".56" = call double @"llvm.floor.f64"(double %".55")
  %".57" = call {i32, i8*}* @"create_float"(double %".56")
  ret {i32, i8*}* %".57"
int_zero:
  %".69" = getelementptr [36 x i8], [36 x i8]* @"str.ZeroDivisionError_3a_20division_20by_20zero", i32 0, i32 0
  call void @"silu_panic"(i8* %".69")
  unreachable
int_ok:
  %".72" = icmp eq i64 %".66", -1
  %".73" = icmp eq i64 %".62", -9223372036854775808
  %".74" = and i1 %".72", %".73"
  br i1 %".74", label %"int_div_overflow", label %"int_div_ok"
int_div_overflow:
  %".76" = getelementptr [44 x i8], [44 x i8]* @"str.OverflowError_3a_20integer_20overflow_20in_20floordiv", i32 0, i32 0
  call void @"silu_panic"(i8* %".76")
  unreachable
int_div_ok:
  %".79" = sdiv i64 %".62", %".66"
  %".80" = srem i64 %".62", %".66"
  %".81" = icmp ne i64 %".80", 0
  %".82" = icmp slt i64 %".80", 0
  %".83" = icmp slt i64 %".66", 0
  %".84" = xor i1 %".82", %".83"
  %".85" = and i1 %".81", %".84"
  %".86" = select  i1 %".85", i64 -1, i64 0
  %".87" = add i64 %".79", %".86"
  %".88" = call {i32, i8*}* @"create_int"(i64 %".87")
  ret {i32, i8*}* %".88"
}

@"str.OverflowError_3a_20integer_20overflow_20in_20floordiv" = constant [44 x i8] c"OverflowError: integer overflow in floordiv\00"
@"str.TypeError_3a_20unsupported_20operand_20type_28s_29_20for_20_2f_2f_3a_20_27_25s_27_20and_20_27_25s_27" = constant [61 x i8] c"TypeError: unsupported operand type(s) for //: '%s' and '%s'\00"
define {i32, i8*}* @"pyobj_mod"({i32, i8*}* %".1", {i32, i8*}* %".2")
{
entry:
  %".4" = icmp eq {i32, i8*}* %".1", null
  %".5" = icmp eq {i32, i8*}* %".2", null
  %".6" = or i1 %".4", %".5"
  br i1 %".6", label %"error", label %"have"
num_check:
  %".24" = icmp eq i32 %".9", 1
  %".25" = icmp eq i32 %".11", 1
  %".26" = or i1 %".24", %".25"
  br i1 %".26", label %"float_op", label %"int_op"
float_op:
  %".28" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".29" = load i8*, i8** %".28"
  %".30" = bitcast i8* %".29" to double*
  %".31" = load double, double* %".30"
  %".32" = bitcast i8* %".29" to i64*
  %".33" = load i64, i64* %".32"
  %".34" = sitofp i64 %".33" to double
  %".35" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 0
  %".36" = load i32, i32* %".35"
  %".37" = icmp eq i32 %".36", 1
  %".38" = select  i1 %".37", double %".31", double %".34"
  %".39" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 1
  %".40" = load i8*, i8** %".39"
  %".41" = bitcast i8* %".40" to double*
  %".42" = load double, double* %".41"
  %".43" = bitcast i8* %".40" to i64*
  %".44" = load i64, i64* %".43"
  %".45" = sitofp i64 %".44" to double
  %".46" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 0
  %".47" = load i32, i32* %".46"
  %".48" = icmp eq i32 %".47", 1
  %".49" = select  i1 %".48", double %".42", double %".45"
  %".50" = fcmp oeq double %".49",              0x0
  br i1 %".50", label %"float_zero", label %"float_ok"
int_op:
  %".65" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".66" = load i8*, i8** %".65"
  %".67" = bitcast i8* %".66" to i64*
  %".68" = load i64, i64* %".67"
  %".69" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 1
  %".70" = load i8*, i8** %".69"
  %".71" = bitcast i8* %".70" to i64*
  %".72" = load i64, i64* %".71"
  %".73" = icmp eq i64 %".72", 0
  br i1 %".73", label %"int_zero", label %"int_ok"
error:
  %".90" = getelementptr [61 x i8], [61 x i8]* @"str.TypeError_3a_20unsupported_20operand_20type_28s_29_20for_20_25_25_3a_20_27_25s_27_20and_20_27_25s_27", i32 0, i32 0
  %".91" = call i8* @"pyobj_type_name"({i32, i8*}* %".2")
  call void @"pyobj_panic_fmt"({i32, i8*}* %".1", i8* %".90", i8* %".91")
  unreachable
have:
  %".8" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 0
  %".9" = load i32, i32* %".8"
  %".10" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 0
  %".11" = load i32, i32* %".10"
  %".12" = icmp eq i32 %".9", 0
  %".13" = icmp eq i32 %".9", 1
  %".14" = icmp eq i32 %".9", 3
  %".15" = or i1 %".13", %".14"
  %".16" = or i1 %".12", %".15"
  %".17" = icmp eq i32 %".11", 0
  %".18" = icmp eq i32 %".11", 1
  %".19" = icmp eq i32 %".11", 3
  %".20" = or i1 %".18", %".19"
  %".21" = or i1 %".17", %".20"
  %".22" = and i1 %".16", %".21"
  br i1 %".22", label %"num_check", label %"error"
float_zero:
  %".52" = getelementptr [36 x i8], [36 x i8]* @"str.ZeroDivisionError_3a_20division_20by_20zero", i32 0, i32 0
  call void @"silu_panic"(i8* %".52")
  unreachable
float_ok:
  %".55" = frem double %".38", %".49"
  %".56" = fcmp one double %".55",              0x0
  %".57" = fcmp olt double %".55",              0x0
  %".58" = fcmp olt double %".49",              0x0
  %".59" = xor i1 %".57", %".58"
  %".60" = and i1 %".56", %".59"
  %".61" = fadd double %".55", %".49"
  %".62" = select  i1 %".60", double %".61", double %".55"
  %".63" = call {i32, i8*}* @"create_float"(double %".62")
  ret {i32, i8*}* %".63"
int_zero:
  %".75" = getelementptr [36 x i8], [36 x i8]* @"str.ZeroDivisionError_3a_20division_20by_20zero", i32 0, i32 0
  call void @"silu_panic"(i8* %".75")
  unreachable
int_ok:
  %".78" = icmp eq i64 %".72", -1
  %".79" = select  i1 %".78", i64 1, i64 %".72"
  %".80" = srem i64 %".68", %".79"
  %".81" = icmp ne i64 %".80", 0
  %".82" = icmp slt i64 %".80", 0
  %".83" = icmp slt i64 %".72", 0
  %".84" = xor i1 %".82", %".83"
  %".85" = and i1 %".81", %".84"
  %".86" = select  i1 %".85", i64 %".72", i64 0
  %".87" = add i64 %".80", %".86"
  %".88" = call {i32, i8*}* @"create_int"(i64 %".87")
  ret {i32, i8*}* %".88"
}

@"str.TypeError_3a_20unsupported_20operand_20type_28s_29_20for_20_25_25_3a_20_27_25s_27_20and_20_27_25s_27" = constant [61 x i8] c"TypeError: unsupported operand type(s) for %%: '%s' and '%s'\00"
define {i32, i8*}* @"pyobj_bitor"({i32, i8*}* %".1", {i32, i8*}* %".2")
{
entry:
  %".4" = icmp eq {i32, i8*}* %".1", null
  %".5" = icmp eq {i32, i8*}* %".2", null
  %".6" = or i1 %".4", %".5"
  br i1 %".6", label %"error", label %"have"
num_check:
  %".24" = icmp eq i32 %".9", 1
  %".25" = icmp eq i32 %".11", 1
  %".26" = or i1 %".24", %".25"
  br i1 %".26", label %"error", label %"int_op"
int_op:
  %".28" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".29" = load i8*, i8** %".28"
  %".30" = bitcast i8* %".29" to i64*
  %".31" = load i64, i64* %".30"
  %".32" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 1
  %".33" = load i8*, i8** %".32"
  %".34" = bitcast i8* %".33" to i64*
  %".35" = load i64, i64* %".34"
  %".36" = or i64 %".31", %".35"
  %".37" = icmp eq i32 %".9", 3
  %".38" = icmp eq i32 %".11", 3
  %".39" = and i1 %".37", %".38"
  br i1 %".39", label %"bool_op", label %"int_box"
error:
  %".46" = getelementptr [60 x i8], [60 x i8]* @"str.TypeError_3a_20unsupported_20operand_20type_28s_29_20for_20_7c_3a_20_27_25s_27_20and_20_27_25s_27", i32 0, i32 0
  %".47" = call i8* @"pyobj_type_name"({i32, i8*}* %".2")
  call void @"pyobj_panic_fmt"({i32, i8*}* %".1", i8* %".46", i8* %".47")
  unreachable
have:
  %".8" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 0
  %".9" = load i32, i32* %".8"
  %".10" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 0
  %".11" = load i32, i32* %".10"
  %".12" = icmp eq i32 %".9", 0
  %".13" = icmp eq i32 %".9", 1
  %".14" = icmp eq i32 %".9", 3
  %".15" = or i1 %".13", %".14"
  %".16" = or i1 %".12", %".15"
  %".17" = icmp eq i32 %".11", 0
  %".18" = icmp eq i32 %".11", 1
  %".19" = icmp eq i32 %".11", 3
  %".20" = or i1 %".18", %".19"
  %".21" = or i1 %".17", %".20"
  %".22" = and i1 %".16", %".21"
  br i1 %".22", label %"num_check", label %"error"
bool_op:
  %".41" = icmp ne i64 %".36", 0
  %".42" = call {i32, i8*}* @"create_bool"(i1 %".41")
  ret {i32, i8*}* %".42"
int_box:
  %".44" = call {i32, i8*}* @"create_int"(i64 %".36")
  ret {i32, i8*}* %".44"
}

@"str.TypeError_3a_20unsupported_20operand_20type_28s_29_20for_20_7c_3a_20_27_25s_27_20and_20_27_25s_27" = constant [60 x i8] c"TypeError: unsupported operand type(s) for |: '%s' and '%s'\00"
define {i32, i8*}* @"pyobj_bitand"({i32, i8*}* %".1", {i32, i8*}* %".2")
{
entry:
  %".4" = icmp eq {i32, i8*}* %".1", null
  %".5" = icmp eq {i32, i8*}* %".2", null
  %".6" = or i1 %".4", %".5"
  br i1 %".6", label %"error", label %"have"
num_check:
  %".24" = icmp eq i32 %".9", 1
  %".25" = icmp eq i32 %".11", 1
  %".26" = or i1 %".24", %".25"
  br i1 %".26", label %"error", label %"int_op"
int_op:
  %".28" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".29" = load i8*, i8** %".28"
  %".30" = bitcast i8* %".29" to i64*
  %".31" = load i64, i64* %".30"
  %".32" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 1
  %".33" = load i8*, i8** %".32"
  %".34" = bitcast i8* %".33" to i64*
  %".35" = load i64, i64* %".34"
  %".36" = and i64 %".31", %".35"
  %".37" = icmp eq i32 %".9", 3
  %".38" = icmp eq i32 %".11", 3
  %".39" = and i1 %".37", %".38"
  br i1 %".39", label %"bool_op", label %"int_box"
error:
  %".46" = getelementptr [60 x i8], [60 x i8]* @"str.TypeError_3a_20unsupported_20operand_20type_28s_29_20for_20_26_3a_20_27_25s_27_20and_20_27_25s_27", i32 0, i32 0
  %".47" = call i8* @"pyobj_type_name"({i32, i8*}* %".2")
  call void @"pyobj_panic_fmt"({i32, i8*}* %".1", i8* %".46", i8* %".47")
  unreachable
have:
  %".8" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 0
  %".9" = load i32, i32* %".8"
  %".10" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 0
  %".11" = load i32, i32* %".10"
  %".12" = icmp eq i32 %".9", 0
  %".13" = icmp eq i32 %".9", 1
  %".14" = icmp eq i32 %".9", 3
  %".15" = or i1 %".13", %".14"
  %".16" = or i1 %".12", %".15"
  %".17" = icmp eq i32 %".11", 0
  %".18" = icmp eq i32 %".11", 1
  %".19" = icmp eq i32 %".11", 3
  %".20" = or i1 %".18", %".19"
  %".21" = or i1 %".17", %".20"
  %".22" = and i1 %".16", %".21"
  br i1 %".22", label %"num_check", label %"error"
bool_op:
  %".41" = icmp ne i64 %".36", 0
  %".42" = call {i32, i8*}* @"create_bool"(i1 %".41")
  ret {i32, i8*}* %".42"
int_box:
  %".44" = call {i32, i8*}* @"create_int"(i64 %".36")
  ret {i32, i8*}* %".44"
}

@"str.TypeError_3a_20unsupported_20operand_20type_28s_29_20for_20_26_3a_20_27_25s_27_20and_20_27_25s_27" = constant [60 x i8] c"TypeError: unsupported operand type(s) for &: '%s' and '%s'\00"
define {i32, i8*}* @"pyobj_bitxor"({i32, i8*}* %".1", {i32, i8*}* %".2")
{
entry:
  %".4" = icmp eq {i32, i8*}* %".1", null
  %".5" = icmp eq {i32, i8*}* %".2", null
  %".6" = or i1 %".4", %".5"
  br i1 %".6", label %"error", label %"have"
num_check:
  %".24" = icmp eq i32 %".9", 1
  %".25" = icmp eq i32 %".11", 1
  %".26" = or i1 %".24", %".25"
  br i1 %".26", label %"error", label %"int_op"
int_op:
  %".28" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".29" = load i8*, i8** %".28"
  %".30" = bitcast i8* %".29" to i64*
  %".31" = load i64, i64* %".30"
  %".32" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 1
  %".33" = load i8*, i8** %".32"
  %".34" = bitcast i8* %".33" to i64*
  %".35" = load i64, i64* %".34"
  %".36" = xor i64 %".31", %".35"
  %".37" = icmp eq i32 %".9", 3
  %".38" = icmp eq i32 %".11", 3
  %".39" = and i1 %".37", %".38"
  br i1 %".39", label %"bool_op", label %"int_box"
error:
  %".46" = getelementptr [60 x i8], [60 x i8]* @"str.TypeError_3a_20unsupported_20operand_20type_28s_29_20for_20_5e_3a_20_27_25s_27_20and_20_27_25s_27", i32 0, i32 0
  %".47" = call i8* @"pyobj_type_name"({i32, i8*}* %".2")
  call void @"pyobj_panic_fmt"({i32, i8*}* %".1", i8* %".46", i8* %".47")
  unreachable
have:
  %".8" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 0
  %".9" = load i32, i32* %".8"
  %".10" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 0
  %".11" = load i32, i32* %".10"
  %".12" = icmp eq i32 %".9", 0
  %".13" = icmp eq i32 %".9", 1
  %".14" = icmp eq i32 %".9", 3
  %".15" = or i1 %".13", %".14"
  %".16" = or i1 %".12", %".15"
  %".17" = icmp eq i32 %".11", 0
  %".18" = icmp eq i32 %".11", 1
  %".19" = icmp eq i32 %".11", 3
  %".20" = or i1 %".18", %".19"
  %".21" = or i1 %".17", %".20"
  %".22" = and i1 %".16", %".21"
  br i1 %".22", label %"num_check", label %"error"
bool_op:
  %".41" = icmp ne i64 %".36", 0
  %".42" = call {i32, i8*}* @"create_bool"(i1 %".41")
  ret {i32, i8*}* %".42"
int_box:
  %".44" = call {i32, i8*}* @"create_int"(i64 %".36")
  ret {i32, i8*}* %".44"
}

@"str.TypeError_3a_20unsupported_20operand_20type_28s_29_20for_20_5e_3a_20_27_25s_27_20and_20_27_25s_27" = constant [60 x i8] c"TypeError: unsupported operand type(s) for ^: '%s' and '%s'\00"
define {i32, i8*}* @"pyobj_shl"({i32, i8*}* %".1", {i32, i8*}* %".2")
{
entry:
  %".4" = icmp eq {i32, i8*}* %".1", null
  %".5" = icmp eq {i32, i8*}* %".2", null
  %".6" = or i1 %".4", %".5"
  br i1 %".6", label %"error", label %"have"
num_check:
  %".24" = icmp eq i32 %".9", 1
  %".25" = icmp eq i32 %".11", 1
  %".26" = or i1 %".24", %".25"
  br i1 %".26", label %"error", label %"int_op"
int_op:
  %".28" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".29" = load i8*, i8** %".28"
  %".30" = bitcast i8* %".29" to i64*
  %".31" = load i64, i64* %".30"
  %".32" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 1
  %".33" = load i8*, i8** %".32"
  %".34" = bitcast i8* %".33" to i64*
  %".35" = load i64, i64* %".34"
  %".36" = shl i64 %".31", %".35"
  %".37" = call {i32, i8*}* @"create_int"(i64 %".36")
  ret {i32, i8*}* %".37"
error:
  %".39" = getelementptr [61 x i8], [61 x i8]* @"str.TypeError_3a_20unsupported_20operand_20type_28s_29_20for_20_3c_3c_3a_20_27_25s_27_20and_20_27_25s_27", i32 0, i32 0
  %".40" = call i8* @"pyobj_type_name"({i32, i8*}* %".2")
  call void @"pyobj_panic_fmt"({i32, i8*}* %".1", i8* %".39", i8* %".40")
  unreachable
have:
  %".8" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 0
  %".9" = load i32, i32* %".8"
  %".10" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 0
  %".11" = load i32, i32* %".10"
  %".12" = icmp eq i32 %".9", 0
  %".13" = icmp eq i32 %".9", 1
  %".14" = icmp eq i32 %".9", 3
  %".15" = or i1 %".13", %".14"
  %".16" = or i1 %".12", %".15"
  %".17" = icmp eq i32 %".11", 0
  %".18" = icmp eq i32 %".11", 1
  %".19" = icmp eq i32 %".11", 3
  %".20" = or i1 %".18", %".19"
  %".21" = or i1 %".17", %".20"
  %".22" = and i1 %".16", %".21"
  br i1 %".22", label %"num_check", label %"error"
}

@"str.TypeError_3a_20unsupported_20operand_20type_28s_29_20for_20_3c_3c_3a_20_27_25s_27_20and_20_27_25s_27" = constant [61 x i8] c"TypeError: unsupported operand type(s) for <<: '%s' and '%s'\00"
define {i32, i8*}* @"pyobj_shr"({i32, i8*}* %".1", {i32, i8*}* %".2")
{
entry:
  %".4" = icmp eq {i32, i8*}* %".1", null
  %".5" = icmp eq {i32, i8*}* %".2", null
  %".6" = or i1 %".4", %".5"
  br i1 %".6", label %"error", label %"have"
num_check:
  %".24" = icmp eq i32 %".9", 1
  %".25" = icmp eq i32 %".11", 1
  %".26" = or i1 %".24", %".25"
  br i1 %".26", label %"error", label %"int_op"
int_op:
  %".28" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".29" = load i8*, i8** %".28"
  %".30" = bitcast i8* %".29" to i64*
  %".31" = load i64, i64* %".30"
  %".32" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 1
  %".33" = load i8*, i8** %".32"
  %".34" = bitcast i8* %".33" to i64*
  %".35" = load i64, i64* %".34"
  %".36" = ashr i64 %".31", %".35"
  %".37" = call {i32, i8*}* @"create_int"(i64 %".36")
  ret {i32, i8*}* %".37"
error:
  %".39" = getelementptr [61 x i8], [61 x i8]* @"str.TypeError_3a_20unsupported_20operand_20type_28s_29_20for_20_3e_3e_3a_20_27_25s_27_20and_20_27_25s_27", i32 0, i32 0
  %".40" = call i8* @"pyobj_type_name"({i32, i8*}* %".2")
  call void @"pyobj_panic_fmt"({i32, i8*}* %".1", i8* %".39", i8* %".40")
  unreachable
have:
  %".8" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 0
  %".9" = load i32, i32* %".8"
  %".10" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 0
  %".11" = load i32, i32* %".10"
  %".12" = icmp eq i32 %".9", 0
  %".13" = icmp eq i32 %".9", 1
  %".14" = icmp eq i32 %".9", 3
  %".15" = or i1 %".13", %".14"
  %".16" = or i1 %".12", %".15"
  %".17" = icmp eq i32 %".11", 0
  %".18" = icmp eq i32 %".11", 1
  %".19" = icmp eq i32 %".11", 3
  %".20" = or i1 %".18", %".19"
  %".21" = or i1 %".17", %".20"
  %".22" = and i1 %".16", %".21"
  br i1 %".22", label %"num_check", label %"error"
}

@"str.TypeError_3a_20unsupported_20operand_20type_28s_29_20for_20_3e_3e_3a_20_27_25s_27_20and_20_27_25s_27" = constant [61 x i8] c"TypeError: unsupported operand type(s) for >>: '%s' and '%s'\00"
define {i32, i8*}* @"pyobj_make_instance"(i64 %".1", i8* %".2")
{
entry:
  %".4" = call i8* @"malloc"(i64 16)
  %".5" = bitcast i8* %".4" to {i64, i8*}*
  %".6" = getelementptr {i64, i8*}, {i64, i8*}* %".5", i32 0, i32 0
  store i64 %".1", i64* %".6"
  %".8" = getelementptr {i64, i8*}, {i64, i8*}* %".5", i32 0, i32 1
  store i8* %".2", i8** %".8"
  %".10" = call i8* @"malloc"(i64 16)
  %".11" = bitcast i8* %".10" to {i32, i8*}*
  %".12" = getelementptr {i32, i8*}, {i32, i8*}* %".11", i32 0, i32 0
  store i32 6, i32* %".12"
  %".14" = getelementptr {i32, i8*}, {i32, i8*}* %".11", i32 0, i32 1
  store i8* %".4", i8** %".14"
  ret {i32, i8*}* %".11"
}

define i8* @"pyobj_instance_ptr"({i32, i8*}* %".1")
{
entry:
  %".3" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".4" = load i8*, i8** %".3"
  %".5" = bitcast i8* %".4" to {i64, i8*}*
  %".6" = getelementptr {i64, i8*}, {i64, i8*}* %".5", i32 0, i32 1
  %".7" = load i8*, i8** %".6"
  ret i8* %".7"
}

@"silu_no_cid" = global i64 -1
define i64 @"pyobj_instance_cid"({i32, i8*}* %".1")
{
entry:
  %".3" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 0
  %".4" = load i32, i32* %".3"
  %".5" = icmp eq i32 %".4", 6
  %".6" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".7" = load i8*, i8** %".6"
  %".8" = bitcast i8* %".7" to {i64, i8*}*
  %".9" = getelementptr {i64, i8*}, {i64, i8*}* %".8", i32 0, i32 0
  %".10" = select  i1 %".5", i64* %".9", i64* @"silu_no_cid"
  %".11" = load i64, i64* %".10"
  ret i64 %".11"
}

define {i32, i8*}* @"pyobj_fnref"(i64 %".1", {i32, i8*}* %".2")
{
entry:
  %".4" = call i8* @"malloc"(i64 16)
  %".5" = bitcast i8* %".4" to {i32, i8*}*
  %".6" = getelementptr {i32, i8*}, {i32, i8*}* %".5", i32 0, i32 0
  store i32 7, i32* %".6"
  %".8" = call i8* @"malloc"(i64 16)
  %".9" = bitcast i8* %".8" to {i64, {i32, i8*}*}*
  %".10" = getelementptr {i64, {i32, i8*}*}, {i64, {i32, i8*}*}* %".9", i32 0, i32 0
  store i64 %".1", i64* %".10"
  %".12" = getelementptr {i64, {i32, i8*}*}, {i64, {i32, i8*}*}* %".9", i32 0, i32 1
  store {i32, i8*}* %".2", {i32, i8*}** %".12"
  %".14" = getelementptr {i32, i8*}, {i32, i8*}* %".5", i32 0, i32 1
  store i8* %".8", i8** %".14"
  ret {i32, i8*}* %".5"
}

define {i32, i8*}* @"pyobj_fn_self"({i32, i8*}* %".1")
{
entry:
  %".3" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".4" = load i8*, i8** %".3"
  %".5" = bitcast i8* %".4" to {i64, {i32, i8*}*}*
  %".6" = getelementptr {i64, {i32, i8*}*}, {i64, {i32, i8*}*}* %".5", i32 0, i32 1
  %".7" = load {i32, i8*}*, {i32, i8*}** %".6"
  ret {i32, i8*}* %".7"
}

define i64 @"pyobj_fn_index"({i32, i8*}* %".1")
{
entry:
  %".3" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".4" = load i8*, i8** %".3"
  %".5" = bitcast i8* %".4" to i64*
  %".6" = load i64, i64* %".5"
  ret i64 %".6"
}

define i8* @"float_repr"(double %".1")
{
entry:
  %"fr_ebuf" = alloca i8, i32 40
  %"fr_digs" = alloca i8, i32 24
  %"fr_p" = alloca i32
  %"fr_ei" = alloca i64
  %"fr_nd" = alloca i64
  %"fr_exp" = alloca i64
  %"fr_w" = alloca i64
  %"fr_k" = alloca i64
  %".3" = call i8* @"malloc"(i64 40)
  %".4" = fcmp uno double %".1", %".1"
  br i1 %".4", label %"nan", label %"not_nan"
nan:
  store i8 110, i8* %".3"
  %".7" = getelementptr i8, i8* %".3", i64 1
  store i8 97, i8* %".7"
  %".9" = getelementptr i8, i8* %".3", i64 2
  store i8 110, i8* %".9"
  %".11" = getelementptr i8, i8* %".3", i64 3
  store i8 0, i8* %".11"
  ret i8* %".3"
not_nan:
  %".14" = bitcast double %".1" to i64
  %".15" = icmp slt i64 %".14", 0
  %".16" = and i64 %".14", 9223372036854775807
  %".17" = bitcast i64 %".16" to double
  %".18" = icmp eq i64 %".16", 9218868437227405312
  br i1 %".18", label %"inf", label %"not_inf"
inf:
  store i8 45, i8* %".3"
  %".21" = select  i1 %".15", i64 1, i64 0
  %".22" = getelementptr i8, i8* %".3", i64 %".21"
  store i8 105, i8* %".22"
  %".24" = add i64 %".21", 1
  %".25" = getelementptr i8, i8* %".3", i64 %".24"
  store i8 110, i8* %".25"
  %".27" = add i64 %".21", 2
  %".28" = getelementptr i8, i8* %".3", i64 %".27"
  store i8 102, i8* %".28"
  %".30" = add i64 %".21", 3
  %".31" = getelementptr i8, i8* %".3", i64 %".30"
  store i8 0, i8* %".31"
  ret i8* %".3"
not_inf:
  %".34" = icmp eq i64 %".16", 0
  br i1 %".34", label %"zero", label %"finite"
zero:
  store i8 45, i8* %".3"
  %".37" = select  i1 %".15", i64 1, i64 0
  %".38" = getelementptr i8, i8* %".3", i64 %".37"
  store i8 48, i8* %".38"
  %".40" = add i64 %".37", 1
  %".41" = getelementptr i8, i8* %".3", i64 %".40"
  store i8 46, i8* %".41"
  %".43" = add i64 %".37", 2
  %".44" = getelementptr i8, i8* %".3", i64 %".43"
  store i8 48, i8* %".44"
  %".46" = add i64 %".37", 3
  %".47" = getelementptr i8, i8* %".3", i64 %".46"
  store i8 0, i8* %".47"
  ret i8* %".3"
finite:
  %".50" = getelementptr [5 x i8], [5 x i8]* @"str._25._2ae", i32 0, i32 0
  store i32 1, i32* %"fr_p"
  br label %"try_p"
try_p:
  %".53" = load i32, i32* %"fr_p"
  %".54" = sub i32 %".53", 1
  %".55" = call i32 (i8*, i64, i8*, ...) @"snprintf"(i8* %"fr_ebuf", i64 40, i8* %".50", i32 %".54", double %".17")
  %".56" = call double @"strtod"(i8* %"fr_ebuf", i8** null)
  %".57" = fcmp oeq double %".56", %".17"
  %".58" = icmp sge i32 %".53", 17
  %".59" = or i1 %".57", %".58"
  br i1 %".59", label %"scan_init", label %"next_p"
next_p:
  %".61" = add i32 %".53", 1
  store i32 %".61", i32* %"fr_p"
  br label %"try_p"
scan_init:
  store i64 0, i64* %"fr_ei"
  store i64 0, i64* %"fr_nd"
  br label %"scan"
scan:
  %".67" = load i64, i64* %"fr_ei"
  %".68" = getelementptr i8, i8* %"fr_ebuf", i64 %".67"
  %".69" = load i8, i8* %".68"
  %".70" = icmp eq i8 %".69", 101
  br i1 %".70", label %"trim", label %"scan_step"
scan_step:
  %".72" = icmp eq i8 %".69", 46
  br i1 %".72", label %"scan_inc", label %"scan_copy"
scan_copy:
  %".74" = load i64, i64* %"fr_nd"
  %".75" = getelementptr i8, i8* %"fr_digs", i64 %".74"
  store i8 %".69", i8* %".75"
  %".77" = add i64 %".74", 1
  store i64 %".77", i64* %"fr_nd"
  br label %"scan_inc"
scan_inc:
  %".80" = add i64 %".67", 1
  store i64 %".80", i64* %"fr_ei"
  br label %"scan"
trim:
  %".83" = load i64, i64* %"fr_nd"
  %".84" = icmp sgt i64 %".83", 1
  br i1 %".84", label %"trim_chk", label %"exp_init"
trim_chk:
  %".86" = sub i64 %".83", 1
  %".87" = getelementptr i8, i8* %"fr_digs", i64 %".86"
  %".88" = load i8, i8* %".87"
  %".89" = icmp eq i8 %".88", 48
  br i1 %".89", label %"trim_dec", label %"exp_init"
trim_dec:
  %".91" = sub i64 %".83", 1
  store i64 %".91", i64* %"fr_nd"
  br label %"trim"
exp_init:
  %".94" = load i64, i64* %"fr_ei"
  %".95" = add i64 %".94", 1
  %".96" = getelementptr i8, i8* %"fr_ebuf", i64 %".95"
  %".97" = load i8, i8* %".96"
  %".98" = icmp eq i8 %".97", 45
  store i64 0, i64* %"fr_exp"
  %".100" = add i64 %".94", 2
  store i64 %".100", i64* %"fr_k"
  br label %"exp_loop"
exp_loop:
  %".103" = load i64, i64* %"fr_k"
  %".104" = getelementptr i8, i8* %"fr_ebuf", i64 %".103"
  %".105" = load i8, i8* %".104"
  %".106" = icmp eq i8 %".105", 0
  br i1 %".106", label %"format", label %"exp_step"
exp_step:
  %".108" = load i64, i64* %"fr_exp"
  %".109" = sub i8 %".105", 48
  %".110" = zext i8 %".109" to i64
  %".111" = mul i64 %".108", 10
  %".112" = add i64 %".111", %".110"
  store i64 %".112", i64* %"fr_exp"
  %".114" = add i64 %".103", 1
  store i64 %".114", i64* %"fr_k"
  br label %"exp_loop"
format:
  %".117" = load i64, i64* %"fr_exp"
  %".118" = sub i64 0, %".117"
  %".119" = select  i1 %".98", i64 %".118", i64 %".117"
  %".120" = add i64 %".119", 1
  %".121" = load i64, i64* %"fr_nd"
  store i8 45, i8* %".3"
  %".123" = select  i1 %".15", i64 1, i64 0
  store i64 %".123", i64* %"fr_w"
  %".125" = icmp sle i64 %".120", -4
  %".126" = icmp sgt i64 %".120", 16
  %".127" = or i1 %".125", %".126"
  br i1 %".127", label %"sci", label %"fix_chk"
sci:
  %".129" = load i64, i64* %"fr_w"
  %".130" = load i8, i8* %"fr_digs"
  %".131" = getelementptr i8, i8* %".3", i64 %".129"
  store i8 %".130", i8* %".131"
  %".133" = add i64 %".129", 1
  store i64 %".133", i64* %"fr_w"
  %".135" = icmp sgt i64 %".121", 1
  br i1 %".135", label %"sci_frac", label %"sci_exp"
sci_frac:
  %".137" = load i64, i64* %"fr_w"
  %".138" = getelementptr i8, i8* %".3", i64 %".137"
  store i8 46, i8* %".138"
  %".140" = sub i64 %".121", 1
  %".141" = add i64 %".137", 1
  %".142" = getelementptr i8, i8* %".3", i64 %".141"
  %".143" = getelementptr i8, i8* %"fr_digs", i64 1
  call void @"llvm.memcpy.p0i8.p0i8.i64"(i8* %".142", i8* %".143", i64 %".140", i1 0)
  %".145" = add i64 %".137", %".121"
  store i64 %".145", i64* %"fr_w"
  br label %"sci_exp"
sci_exp:
  %".148" = load i64, i64* %"fr_w"
  %".149" = load i64, i64* %"fr_k"
  %".150" = sub i64 %".149", %".94"
  %".151" = add i64 %".150", 1
  %".152" = getelementptr i8, i8* %".3", i64 %".148"
  %".153" = getelementptr i8, i8* %"fr_ebuf", i64 %".94"
  call void @"llvm.memcpy.p0i8.p0i8.i64"(i8* %".152", i8* %".153", i64 %".151", i1 0)
  ret i8* %".3"
fix_chk:
  %".156" = icmp sle i64 %".120", 0
  br i1 %".156", label %"fix_small", label %"fix_big_chk"
fix_small:
  %".158" = load i64, i64* %"fr_w"
  %".159" = getelementptr i8, i8* %".3", i64 %".158"
  store i8 48, i8* %".159"
  %".161" = add i64 %".158", 1
  %".162" = getelementptr i8, i8* %".3", i64 %".161"
  store i8 46, i8* %".162"
  %".164" = add i64 %".158", 2
  store i64 %".164", i64* %"fr_w"
  %".166" = sub i64 0, %".120"
  store i64 0, i64* %"fr_k"
  br label %"fsmall_z"
fsmall_z:
  %".169" = load i64, i64* %"fr_k"
  %".170" = icmp slt i64 %".169", %".166"
  br i1 %".170", label %"fsmall_zb", label %"fsmall_end"
fsmall_zb:
  %".172" = load i64, i64* %"fr_w"
  %".173" = getelementptr i8, i8* %".3", i64 %".172"
  store i8 48, i8* %".173"
  %".175" = add i64 %".172", 1
  store i64 %".175", i64* %"fr_w"
  %".177" = add i64 %".169", 1
  store i64 %".177", i64* %"fr_k"
  br label %"fsmall_z"
fsmall_end:
  %".180" = load i64, i64* %"fr_w"
  %".181" = getelementptr i8, i8* %".3", i64 %".180"
  call void @"llvm.memcpy.p0i8.p0i8.i64"(i8* %".181", i8* %"fr_digs", i64 %".121", i1 0)
  %".183" = add i64 %".180", %".121"
  %".184" = getelementptr i8, i8* %".3", i64 %".183"
  store i8 0, i8* %".184"
  ret i8* %".3"
fix_big_chk:
  %".187" = icmp sge i64 %".120", %".121"
  br i1 %".187", label %"fix_int", label %"fix_mid"
fix_int:
  %".189" = load i64, i64* %"fr_w"
  %".190" = getelementptr i8, i8* %".3", i64 %".189"
  call void @"llvm.memcpy.p0i8.p0i8.i64"(i8* %".190", i8* %"fr_digs", i64 %".121", i1 0)
  %".192" = add i64 %".189", %".121"
  store i64 %".192", i64* %"fr_w"
  %".194" = sub i64 %".120", %".121"
  store i64 0, i64* %"fr_k"
  br label %"fint_z"
fint_z:
  %".197" = load i64, i64* %"fr_k"
  %".198" = icmp slt i64 %".197", %".194"
  br i1 %".198", label %"fint_zb", label %"fint_end"
fint_zb:
  %".200" = load i64, i64* %"fr_w"
  %".201" = getelementptr i8, i8* %".3", i64 %".200"
  store i8 48, i8* %".201"
  %".203" = add i64 %".200", 1
  store i64 %".203", i64* %"fr_w"
  %".205" = add i64 %".197", 1
  store i64 %".205", i64* %"fr_k"
  br label %"fint_z"
fint_end:
  %".208" = load i64, i64* %"fr_w"
  %".209" = getelementptr i8, i8* %".3", i64 %".208"
  store i8 46, i8* %".209"
  %".211" = add i64 %".208", 1
  %".212" = getelementptr i8, i8* %".3", i64 %".211"
  store i8 48, i8* %".212"
  %".214" = add i64 %".208", 2
  %".215" = getelementptr i8, i8* %".3", i64 %".214"
  store i8 0, i8* %".215"
  ret i8* %".3"
fix_mid:
  %".218" = load i64, i64* %"fr_w"
  %".219" = getelementptr i8, i8* %".3", i64 %".218"
  call void @"llvm.memcpy.p0i8.p0i8.i64"(i8* %".219", i8* %"fr_digs", i64 %".120", i1 0)
  %".221" = add i64 %".218", %".120"
  %".222" = getelementptr i8, i8* %".3", i64 %".221"
  store i8 46, i8* %".222"
  %".224" = sub i64 %".121", %".120"
  %".225" = add i64 %".221", 1
  %".226" = getelementptr i8, i8* %".3", i64 %".225"
  %".227" = getelementptr i8, i8* %"fr_digs", i64 %".120"
  call void @"llvm.memcpy.p0i8.p0i8.i64"(i8* %".226", i8* %".227", i64 %".224", i1 0)
  %".229" = add i64 %".221", 1
  %".230" = add i64 %".229", %".224"
  %".231" = getelementptr i8, i8* %".3", i64 %".230"
  store i8 0, i8* %".231"
  ret i8* %".3"
}

@"str._25._2ae" = constant [5 x i8] c"%.*e\00"
define i1 @"pyobj_repr_dquote"(i8* %".1", i64 %".2")
{
dq_entry:
  %"dq_i" = alloca i64
  %"dq_has_s" = alloca i1
  %"dq_has_d" = alloca i1
  store i64 0, i64* %"dq_i"
  store i1 0, i1* %"dq_has_s"
  store i1 0, i1* %"dq_has_d"
  br label %"dq_cond"
dq_cond:
  %".8" = load i64, i64* %"dq_i"
  %".9" = icmp slt i64 %".8", %".2"
  br i1 %".9", label %"dq_body", label %"dq_done"
dq_body:
  %".11" = getelementptr i8, i8* %".1", i64 %".8"
  %".12" = load i8, i8* %".11"
  %".13" = icmp eq i8 %".12", 39
  %".14" = icmp eq i8 %".12", 34
  %".15" = load i1, i1* %"dq_has_s"
  %".16" = or i1 %".15", %".13"
  store i1 %".16", i1* %"dq_has_s"
  %".18" = load i1, i1* %"dq_has_d"
  %".19" = or i1 %".18", %".14"
  store i1 %".19", i1* %"dq_has_d"
  br label %"dq_step"
dq_step:
  %".22" = load i64, i64* %"dq_i"
  %".23" = add i64 %".22", 1
  store i64 %".23", i64* %"dq_i"
  br label %"dq_cond"
dq_done:
  %".26" = load i1, i1* %"dq_has_s"
  %".27" = load i1, i1* %"dq_has_d"
  %".28" = xor i1 %".27", -1
  %".29" = and i1 %".26", %".28"
  ret i1 %".29"
}

define void @"pyobj_repr_print_body"(i8* %".1", i64 %".2", i1 %".3")
{
esc_entry:
  %".5" = getelementptr [17 x i8], [17 x i8]* @"str.0123456789abcdef", i32 0, i32 0
  %"esc_i" = alloca i64
  %"esc_run" = alloca i64
  %"esc_buf" = alloca [4 x i8]
  %".6" = bitcast [4 x i8]* %"esc_buf" to i8*
  store i64 0, i64* %"esc_i"
  store i64 0, i64* %"esc_run"
  br label %"esc_cond"
esc_cond:
  %".10" = load i64, i64* %"esc_i"
  %".11" = icmp slt i64 %".10", %".2"
  br i1 %".11", label %"esc_body", label %"esc_done"
esc_body:
  %".13" = getelementptr i8, i8* %".1", i64 %".10"
  %".14" = load i8, i8* %".13"
  %".15" = icmp eq i8 %".14", 92
  %".16" = icmp eq i8 %".14", 10
  %".17" = icmp eq i8 %".14", 13
  %".18" = icmp eq i8 %".14", 9
  %".19" = icmp eq i8 %".14", 39
  %".20" = xor i1 %".3", -1
  %".21" = and i1 %".19", %".20"
  %".22" = or i1 %".17", %".18"
  %".23" = or i1 %".16", %".22"
  %".24" = or i1 %".15", %".23"
  %".25" = or i1 %".24", %".21"
  br i1 %".25", label %"esc_pre_named", label %"esc_hex_chk"
esc_pre_named:
  %".27" = load i64, i64* %"esc_run"
  %".28" = icmp slt i64 %".27", %".10"
  br i1 %".28", label %"esc_flush_named", label %"esc_named"
esc_flush_named:
  %".30" = load i64, i64* %"esc_run"
  %".31" = getelementptr i8, i8* %".1", i64 %".30"
  %".32" = sub i64 %".10", %".30"
  %".33" = getelementptr [5 x i8], [5 x i8]* @"str._25._2as", i32 0, i32 0
  %".34" = trunc i64 %".32" to i32
  %".35" = call i32 (i8*, ...) @"printf"(i8* %".33", i32 %".34", i8* %".31")
  br label %"esc_named"
esc_named:
  %".37" = select  i1 %".18", i8 116, i8 39
  %".38" = select  i1 %".17", i8 114, i8 %".37"
  %".39" = select  i1 %".16", i8 110, i8 %".38"
  %".40" = select  i1 %".15", i8 92, i8 %".39"
  %".41" = getelementptr i8, i8* %".6", i32 0
  store i8 92, i8* %".41"
  %".43" = getelementptr i8, i8* %".6", i32 1
  store i8 %".40", i8* %".43"
  %".45" = getelementptr [5 x i8], [5 x i8]* @"str._25._2as", i32 0, i32 0
  %".46" = trunc i64 2 to i32
  %".47" = call i32 (i8*, ...) @"printf"(i8* %".45", i32 %".46", i8* %".6")
  %".48" = add i64 %".10", 1
  store i64 %".48", i64* %"esc_run"
  br label %"esc_adv"
esc_hex_chk:
  %".51" = icmp ult i8 %".14", 32
  %".52" = icmp eq i8 %".14", 127
  %".53" = or i1 %".51", %".52"
  br i1 %".53", label %"esc_pre_hex", label %"esc_plain"
esc_pre_hex:
  %".55" = load i64, i64* %"esc_run"
  %".56" = icmp slt i64 %".55", %".10"
  br i1 %".56", label %"esc_flush_hex", label %"esc_hex"
esc_flush_hex:
  %".58" = load i64, i64* %"esc_run"
  %".59" = getelementptr i8, i8* %".1", i64 %".58"
  %".60" = sub i64 %".10", %".58"
  %".61" = getelementptr [5 x i8], [5 x i8]* @"str._25._2as", i32 0, i32 0
  %".62" = trunc i64 %".60" to i32
  %".63" = call i32 (i8*, ...) @"printf"(i8* %".61", i32 %".62", i8* %".59")
  br label %"esc_hex"
esc_hex:
  %".65" = lshr i8 %".14", 4
  %".66" = and i8 %".14", 15
  %".67" = getelementptr i8, i8* %".6", i32 0
  store i8 92, i8* %".67"
  %".69" = getelementptr i8, i8* %".6", i32 1
  store i8 120, i8* %".69"
  %".71" = zext i8 %".65" to i32
  %".72" = getelementptr i8, i8* %".5", i32 %".71"
  %".73" = load i8, i8* %".72"
  %".74" = getelementptr i8, i8* %".6", i32 2
  store i8 %".73", i8* %".74"
  %".76" = zext i8 %".66" to i32
  %".77" = getelementptr i8, i8* %".5", i32 %".76"
  %".78" = load i8, i8* %".77"
  %".79" = getelementptr i8, i8* %".6", i32 3
  store i8 %".78", i8* %".79"
  %".81" = getelementptr [5 x i8], [5 x i8]* @"str._25._2as", i32 0, i32 0
  %".82" = trunc i64 4 to i32
  %".83" = call i32 (i8*, ...) @"printf"(i8* %".81", i32 %".82", i8* %".6")
  %".84" = add i64 %".10", 1
  store i64 %".84", i64* %"esc_run"
  br label %"esc_adv"
esc_plain:
  br label %"esc_adv"
esc_adv:
  %".88" = add i64 %".10", 1
  store i64 %".88", i64* %"esc_i"
  br label %"esc_cond"
esc_done:
  %".91" = load i64, i64* %"esc_run"
  %".92" = icmp slt i64 %".91", %".2"
  br i1 %".92", label %"esc_flush_tail", label %"esc_leave"
esc_flush_tail:
  %".94" = load i64, i64* %"esc_run"
  %".95" = getelementptr i8, i8* %".1", i64 %".94"
  %".96" = sub i64 %".2", %".94"
  %".97" = getelementptr [5 x i8], [5 x i8]* @"str._25._2as", i32 0, i32 0
  %".98" = trunc i64 %".96" to i32
  %".99" = call i32 (i8*, ...) @"printf"(i8* %".97", i32 %".98", i8* %".95")
  br label %"esc_leave"
esc_leave:
  ret void
}

@"str.0123456789abcdef" = constant [17 x i8] c"0123456789abcdef\00"
@"str._25._2as" = constant [5 x i8] c"%.*s\00"
define void @"pyobj_print"({i32, i8*}* %".1")
{
entry:
  %".3" = icmp eq {i32, i8*}* %".1", null
  br i1 %".3", label %"print_null", label %"dispatch"
print_null:
  %".5" = getelementptr [5 x i8], [5 x i8]* @"str.None", i32 0, i32 0
  %".6" = call i32 (i8*, ...) @"printf"(i8* %".5")
  ret void
dispatch:
  %".8" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 0
  %".9" = load i32, i32* %".8"
  switch i32 %".9", label %"default" [i32 0, label %"print_int" i32 1, label %"print_float" i32 2, label %"print_str" i32 3, label %"print_bool" i32 4, label %"print_list" i32 8, label %"print_set" i32 5, label %"print_dict" i32 9, label %"print_tuple"]
print_int:
  %".169" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".170" = load i8*, i8** %".169"
  %".171" = bitcast i8* %".170" to i64*
  %".172" = load i64, i64* %".171"
  %".173" = getelementptr [4 x i8], [4 x i8]* @"str._25ld", i32 0, i32 0
  %".174" = call i32 (i8*, ...) @"printf"(i8* %".173", i64 %".172")
  ret void
print_float:
  %".151" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".152" = load i8*, i8** %".151"
  %".153" = bitcast i8* %".152" to double*
  %".154" = load double, double* %".153"
  %".155" = call i8* @"float_repr"(double %".154")
  %".156" = getelementptr [3 x i8], [3 x i8]* @"str._25s", i32 0, i32 0
  %".157" = call i32 (i8*, ...) @"printf"(i8* %".156", i8* %".155")
  ret void
print_str:
  %".176" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".177" = load i8*, i8** %".176"
  %".178" = bitcast i8* %".177" to {i32, i8*}*
  %".179" = getelementptr {i32, i8*}, {i32, i8*}* %".178", i32 0, i32 1
  %".180" = load i8*, i8** %".179"
  %".181" = getelementptr {i32, i8*}, {i32, i8*}* %".178", i32 0, i32 0
  %".182" = load i32, i32* %".181"
  %".183" = getelementptr [5 x i8], [5 x i8]* @"str._25._2as", i32 0, i32 0
  %".184" = call i32 (i8*, ...) @"printf"(i8* %".183", i32 %".182", i8* %".180")
  ret void
print_bool:
  %".159" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".160" = load i8*, i8** %".159"
  %".161" = bitcast i8* %".160" to i64*
  %".162" = load i64, i64* %".161"
  %".163" = icmp ne i64 %".162", 0
  %".164" = getelementptr [5 x i8], [5 x i8]* @"str.True", i32 0, i32 0
  %".165" = getelementptr [6 x i8], [6 x i8]* @"str.False", i32 0, i32 0
  %".166" = select  i1 %".163", i8* %".164", i8* %".165"
  %".167" = call i32 (i8*, ...) @"printf"(i8* %".166")
  ret void
print_list:
  %".11" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".12" = load i8*, i8** %".11"
  %".13" = bitcast i8* %".12" to {i64, i64, {i32, i8*}**}*
  %".14" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".13", i32 0, i32 0
  %".15" = load i64, i64* %".14"
  %".16" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".13", i32 0, i32 2
  %".17" = load {i32, i8*}**, {i32, i8*}*** %".16"
  %".18" = getelementptr [2 x i8], [2 x i8]* @"str._5b", i32 0, i32 0
  %".19" = call i32 (i8*, ...) @"printf"(i8* %".18")
  %"list_print_idx" = alloca i64
  store i64 0, i64* %"list_print_idx"
  br label %"list_loop_check"
print_dict:
  %".106" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".107" = load i8*, i8** %".106"
  %".108" = bitcast i8* %".107" to {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}*
  %".109" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".108", i32 0, i32 1
  %".110" = load i64, i64* %".109"
  %".111" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".108", i32 0, i32 4
  %".112" = load [0 x {{i32, i8*}*, {i32, i8*}*}]*, [0 x {{i32, i8*}*, {i32, i8*}*}]** %".111"
  %".113" = getelementptr [2 x i8], [2 x i8]* @"str._7b", i32 0, i32 0
  %".114" = call i32 (i8*, ...) @"printf"(i8* %".113")
  %"dict_print_idx" = alloca i64
  %"dict_printed" = alloca i64
  store i64 0, i64* %"dict_print_idx"
  store i64 0, i64* %"dict_printed"
  br label %"dict_check"
default:
  %".186" = getelementptr [17 x i8], [17 x i8]* @"str._3cunknown_20object_3e", i32 0, i32 0
  %".187" = call i32 (i8*, ...) @"printf"(i8* %".186")
  ret void
print_tuple:
  %".40" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".41" = load i8*, i8** %".40"
  %".42" = bitcast i8* %".41" to {i64, i64, {i32, i8*}**}*
  %".43" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".42", i32 0, i32 0
  %".44" = load i64, i64* %".43"
  %".45" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".42", i32 0, i32 2
  %".46" = load {i32, i8*}**, {i32, i8*}*** %".45"
  %".47" = getelementptr [2 x i8], [2 x i8]* @"str._28", i32 0, i32 0
  %".48" = call i32 (i8*, ...) @"printf"(i8* %".47")
  %"tuple_print_idx" = alloca i64
  store i64 0, i64* %"tuple_print_idx"
  br label %"tuple_loop_check"
print_set:
  %".72" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".73" = load i8*, i8** %".72"
  %".74" = bitcast i8* %".73" to {i64, i64, {i32, i8*}**}*
  %".75" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".74", i32 0, i32 0
  %".76" = load i64, i64* %".75"
  %".77" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".74", i32 0, i32 2
  %".78" = load {i32, i8*}**, {i32, i8*}*** %".77"
  %".79" = icmp eq i64 %".76", 0
  br i1 %".79", label %"set_empty", label %"set_nonempty"
list_loop_check:
  %".22" = load i64, i64* %"list_print_idx"
  %".23" = icmp slt i64 %".22", %".15"
  br i1 %".23", label %"list_loop_body", label %"list_done"
list_loop_body:
  %".25" = icmp sgt i64 %".22", 0
  br i1 %".25", label %"list_sep", label %"list_elem"
list_loop_incr:
  %".34" = add i64 %".22", 1
  store i64 %".34", i64* %"list_print_idx"
  br label %"list_loop_check"
list_done:
  %".37" = getelementptr [2 x i8], [2 x i8]* @"str._5d", i32 0, i32 0
  %".38" = call i32 (i8*, ...) @"printf"(i8* %".37")
  ret void
list_sep:
  %".27" = getelementptr [3 x i8], [3 x i8]* @"str._2c_20", i32 0, i32 0
  %".28" = call i32 (i8*, ...) @"printf"(i8* %".27")
  br label %"list_elem"
list_elem:
  %".30" = getelementptr {i32, i8*}*, {i32, i8*}** %".17", i64 %".22"
  %".31" = load {i32, i8*}*, {i32, i8*}** %".30"
  call void @"pyobj_repr_print"({i32, i8*}* %".31")
  br label %"list_loop_incr"
tuple_loop_check:
  %".51" = load i64, i64* %"tuple_print_idx"
  %".52" = icmp slt i64 %".51", %".44"
  br i1 %".52", label %"tuple_loop_body", label %"tuple_done"
tuple_loop_body:
  %".54" = icmp sgt i64 %".51", 0
  br i1 %".54", label %"tuple_sep", label %"tuple_elem"
tuple_loop_incr:
  %".63" = add i64 %".51", 1
  store i64 %".63", i64* %"tuple_print_idx"
  br label %"tuple_loop_check"
tuple_done:
  %".66" = icmp eq i64 %".44", 1
  %".67" = getelementptr [3 x i8], [3 x i8]* @"str._2c_29", i32 0, i32 0
  %".68" = getelementptr [2 x i8], [2 x i8]* @"str._29", i32 0, i32 0
  %".69" = select  i1 %".66", i8* %".67", i8* %".68"
  %".70" = call i32 (i8*, ...) @"printf"(i8* %".69")
  ret void
tuple_sep:
  %".56" = getelementptr [3 x i8], [3 x i8]* @"str._2c_20", i32 0, i32 0
  %".57" = call i32 (i8*, ...) @"printf"(i8* %".56")
  br label %"tuple_elem"
tuple_elem:
  %".59" = getelementptr {i32, i8*}*, {i32, i8*}** %".46", i64 %".51"
  %".60" = load {i32, i8*}*, {i32, i8*}** %".59"
  call void @"pyobj_repr_print"({i32, i8*}* %".60")
  br label %"tuple_loop_incr"
set_empty:
  %".81" = getelementptr [6 x i8], [6 x i8]* @"str.set_28_29", i32 0, i32 0
  %".82" = call i32 (i8*, ...) @"printf"(i8* %".81")
  ret void
set_nonempty:
  %".84" = getelementptr [2 x i8], [2 x i8]* @"str._7b", i32 0, i32 0
  %".85" = call i32 (i8*, ...) @"printf"(i8* %".84")
  %"set_print_idx" = alloca i64
  store i64 0, i64* %"set_print_idx"
  br label %"set_loop_check"
set_loop_check:
  %".88" = load i64, i64* %"set_print_idx"
  %".89" = icmp slt i64 %".88", %".76"
  br i1 %".89", label %"set_loop_body", label %"set_done"
set_loop_body:
  %".91" = icmp sgt i64 %".88", 0
  br i1 %".91", label %"set_sep", label %"set_elem"
set_sep:
  %".93" = getelementptr [3 x i8], [3 x i8]* @"str._2c_20", i32 0, i32 0
  %".94" = call i32 (i8*, ...) @"printf"(i8* %".93")
  br label %"set_elem"
set_elem:
  %".96" = getelementptr {i32, i8*}*, {i32, i8*}** %".78", i64 %".88"
  %".97" = load {i32, i8*}*, {i32, i8*}** %".96"
  call void @"pyobj_repr_print"({i32, i8*}* %".97")
  br label %"set_loop_incr"
set_loop_incr:
  %".100" = add i64 %".88", 1
  store i64 %".100", i64* %"set_print_idx"
  br label %"set_loop_check"
set_done:
  %".103" = getelementptr [2 x i8], [2 x i8]* @"str._7d", i32 0, i32 0
  %".104" = call i32 (i8*, ...) @"printf"(i8* %".103")
  ret void
dict_check:
  %".118" = load i64, i64* %"dict_print_idx"
  %".119" = icmp slt i64 %".118", %".110"
  br i1 %".119", label %"dict_body", label %"dict_done"
dict_body:
  %".121" = getelementptr [0 x {{i32, i8*}*, {i32, i8*}*}], [0 x {{i32, i8*}*, {i32, i8*}*}]* %".112", i32 0, i64 %".118"
  %".122" = getelementptr {{i32, i8*}*, {i32, i8*}*}, {{i32, i8*}*, {i32, i8*}*}* %".121", i32 0, i32 0
  %".123" = load {i32, i8*}*, {i32, i8*}** %".122"
  %".124" = icmp ne {i32, i8*}* %".123", null
  br i1 %".124", label %"dict_live", label %"dict_skip"
dict_sep:
  %".132" = getelementptr [3 x i8], [3 x i8]* @"str._2c_20", i32 0, i32 0
  %".133" = call i32 (i8*, ...) @"printf"(i8* %".132")
  br label %"dict_key"
dict_key:
  %".135" = getelementptr {{i32, i8*}*, {i32, i8*}*}, {{i32, i8*}*, {i32, i8*}*}* %".121", i32 0, i32 1
  %".136" = load {i32, i8*}*, {i32, i8*}** %".135"
  call void @"pyobj_repr_print"({i32, i8*}* %".123")
  %".138" = getelementptr [3 x i8], [3 x i8]* @"str._3a_20", i32 0, i32 0
  %".139" = call i32 (i8*, ...) @"printf"(i8* %".138")
  call void @"pyobj_repr_print"({i32, i8*}* %".136")
  br label %"dict_incr"
dict_incr:
  %".142" = load i64, i64* %"dict_printed"
  %".143" = add i64 %".142", 1
  store i64 %".143", i64* %"dict_printed"
  %".145" = add i64 %".118", 1
  store i64 %".145", i64* %"dict_print_idx"
  br label %"dict_check"
dict_done:
  %".148" = getelementptr [2 x i8], [2 x i8]* @"str._7d", i32 0, i32 0
  %".149" = call i32 (i8*, ...) @"printf"(i8* %".148")
  ret void
dict_skip:
  %".126" = add i64 %".118", 1
  store i64 %".126", i64* %"dict_print_idx"
  br label %"dict_check"
dict_live:
  %".129" = load i64, i64* %"dict_printed"
  %".130" = icmp sgt i64 %".129", 0
  br i1 %".130", label %"dict_sep", label %"dict_key"
}

define void @"pyobj_repr_print"({i32, i8*}* %".1")
{
entry:
  %".3" = icmp eq {i32, i8*}* %".1", null
  br i1 %".3", label %"repr_null", label %"repr_tagged"
repr_tagged:
  %".5" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 0
  %".6" = load i32, i32* %".5"
  %".7" = icmp eq i32 %".6", 2
  br i1 %".7", label %"repr_str", label %"repr_other"
repr_str:
  %".9" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".10" = load i8*, i8** %".9"
  %".11" = bitcast i8* %".10" to {i32, i8*}*
  %".12" = getelementptr {i32, i8*}, {i32, i8*}* %".11", i32 0, i32 1
  %".13" = load i8*, i8** %".12"
  %".14" = getelementptr {i32, i8*}, {i32, i8*}* %".11", i32 0, i32 0
  %".15" = load i32, i32* %".14"
  %".16" = zext i32 %".15" to i64
  %".17" = call i1 @"pyobj_repr_dquote"(i8* %".13", i64 %".16")
  %"repr_quote" = alloca i8
  %".18" = select  i1 %".17", i8 34, i8 39
  store i8 %".18", i8* %"repr_quote"
  %".20" = getelementptr [5 x i8], [5 x i8]* @"str._25._2as", i32 0, i32 0
  %".21" = call i32 (i8*, ...) @"printf"(i8* %".20", i32 1, i8* %"repr_quote")
  call void @"pyobj_repr_print_body"(i8* %".13", i64 %".16", i1 %".17")
  store i8 %".18", i8* %"repr_quote"
  %".24" = call i32 (i8*, ...) @"printf"(i8* %".20", i32 1, i8* %"repr_quote")
  ret void
repr_other:
  call void @"pyobj_print"({i32, i8*}* %".1")
  ret void
repr_null:
  %".28" = getelementptr [5 x i8], [5 x i8]* @"str.None", i32 0, i32 0
  %".29" = call i32 (i8*, ...) @"printf"(i8* %".28")
  ret void
}

@"str.None" = constant [5 x i8] c"None\00"
@"str._5b" = constant [2 x i8] c"[\00"
@"str._2c_20" = constant [3 x i8] c", \00"
@"str._5d" = constant [2 x i8] c"]\00"
@"str._28" = constant [2 x i8] c"(\00"
@"str._2c_29" = constant [3 x i8] c",)\00"
@"str._29" = constant [2 x i8] c")\00"
@"str.set_28_29" = constant [6 x i8] c"set()\00"
@"str._7b" = constant [2 x i8] c"{\00"
@"str._7d" = constant [2 x i8] c"}\00"
@"str._3a_20" = constant [3 x i8] c": \00"
@"str.True" = constant [5 x i8] c"True\00"
@"str.False" = constant [6 x i8] c"False\00"
@"str._25ld" = constant [4 x i8] c"%ld\00"
@"str._3cunknown_20object_3e" = constant [17 x i8] c"<unknown object>\00"
define void @"pyobj_require_tag"({i32, i8*}* %".1", i64 %".2", i8* %".3")
{
entry:
  %".5" = icmp ne {i32, i8*}* %".1", null
  br i1 %".5", label %"rt_have", label %"rt_bad"
rt_bad:
  %".16" = getelementptr [50 x i8], [50 x i8]* @"str.AttributeError_3a_20_27_25s_27_20object_20has_20no_20attribute_20_27_25s_27", i32 0, i32 0
  call void @"pyobj_panic_fmt"({i32, i8*}* %".1", i8* %".16", i8* %".3")
  unreachable
rt_have:
  %".7" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 0
  %".8" = load i32, i32* %".7"
  %".9" = zext i32 %".8" to i64
  %".10" = and i64 %".9", 63
  %".11" = shl i64 1, %".10"
  %".12" = and i64 %".11", %".2"
  %".13" = icmp ne i64 %".12", 0
  br i1 %".13", label %"rt_ok", label %"rt_bad"
rt_ok:
  ret void
}

@"str.AttributeError_3a_20_27_25s_27_20object_20has_20no_20attribute_20_27_25s_27" = constant [50 x i8] c"AttributeError: '%s' object has no attribute '%s'\00"
define void @"pyobj_str_arg"({i32, i8*}* %".1")
{
entry:
  %".3" = icmp ne {i32, i8*}* %".1", null
  br i1 %".3", label %"sa_have", label %"sa_bad"
sa_bad:
  %".9" = getelementptr [31 x i8], [31 x i8]* @"str.TypeError_3a_20must_20be_20str_2c_20not_20_25s", i32 0, i32 0
  %".10" = getelementptr [1 x i8], [1 x i8]* @"str.", i32 0, i32 0
  call void @"pyobj_panic_fmt"({i32, i8*}* %".1", i8* %".9", i8* %".10")
  unreachable
sa_have:
  %".5" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 0
  %".6" = load i32, i32* %".5"
  %".7" = icmp eq i32 %".6", 2
  br i1 %".7", label %"sa_ok", label %"sa_bad"
sa_ok:
  ret void
}

@"str.TypeError_3a_20must_20be_20str_2c_20not_20_25s" = constant [31 x i8] c"TypeError: must be str, not %s\00"
@"str." = constant [1 x i8] c"\00"
define i64 @"pyobj_index_arg"({i32, i8*}* %".1", i64 %".2")
{
entry:
  %".4" = icmp eq {i32, i8*}* %".1", null
  br i1 %".4", label %"ia_null", label %"ia_have"
ia_null:
  ret i64 %".2"
ia_have:
  %".7" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 0
  %".8" = load i32, i32* %".7"
  %".9" = icmp eq i32 %".8", 0
  %".10" = icmp eq i32 %".8", 3
  %".11" = or i1 %".9", %".10"
  br i1 %".11", label %"ia_ok", label %"ia_bad"
ia_bad:
  %".18" = getelementptr [78 x i8], [78 x i8]* @"str.TypeError_3a_20slice_20indices_20must_20be_20integers_20or_20None_20or_20have_20an_20_5f_5findex_5f_5f_20method", i32 0, i32 0
  %".19" = getelementptr [1 x i8], [1 x i8]* @"str.", i32 0, i32 0
  call void @"pyobj_panic_fmt"({i32, i8*}* %".1", i8* %".18", i8* %".19")
  unreachable
ia_ok:
  %".13" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".14" = load i8*, i8** %".13"
  %".15" = bitcast i8* %".14" to i64*
  %".16" = load i64, i64* %".15"
  ret i64 %".16"
}

@"str.TypeError_3a_20slice_20indices_20must_20be_20integers_20or_20None_20or_20have_20an_20_5f_5findex_5f_5f_20method" = constant [78 x i8] c"TypeError: slice indices must be integers or None or have an __index__ method\00"
define void @"pyobj_int_arg"({i32, i8*}* %".1")
{
entry:
  %".3" = icmp ne {i32, i8*}* %".1", null
  br i1 %".3", label %"int_arg_have", label %"int_arg_bad"
int_arg_have:
  %".5" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 0
  %".6" = load i32, i32* %".5"
  %".7" = icmp eq i32 %".6", 0
  %".8" = icmp eq i32 %".6", 3
  %".9" = or i1 %".7", %".8"
  br i1 %".9", label %"int_arg_ok", label %"int_arg_bad"
int_arg_bad:
  %".11" = getelementptr [59 x i8], [59 x i8]* @"str.TypeError_3a_20_27_25s_27_20object_20cannot_20be_20interpreted_20as_20an_20integer", i32 0, i32 0
  %".12" = getelementptr [1 x i8], [1 x i8]* @"str.", i32 0, i32 0
  call void @"pyobj_panic_fmt"({i32, i8*}* %".1", i8* %".11", i8* %".12")
  unreachable
int_arg_ok:
  ret void
}

@"str.TypeError_3a_20_27_25s_27_20object_20cannot_20be_20interpreted_20as_20an_20integer" = constant [59 x i8] c"TypeError: '%s' object cannot be interpreted as an integer\00"
define i32 @"pyobj_exit_code"({i32, i8*}* %".1")
{
entry:
  %".3" = icmp ne {i32, i8*}* %".1", null
  br i1 %".3", label %"exit_code_have", label %"exit_code_zero"
exit_code_have:
  %".5" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 0
  %".6" = load i32, i32* %".5"
  %".7" = icmp eq i32 %".6", 0
  %".8" = icmp eq i32 %".6", 3
  %".9" = or i1 %".7", %".8"
  br i1 %".9", label %"exit_code_number", label %"exit_code_zero"
exit_code_number:
  %".11" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".12" = load i8*, i8** %".11"
  %".13" = bitcast i8* %".12" to i64*
  %".14" = load i64, i64* %".13"
  %".15" = trunc i64 %".14" to i32
  ret i32 %".15"
exit_code_zero:
  ret i32 0
}

define {i32, i8*}* @"pyobj_push"({i32, i8*}* %".1", {i32, i8*}* %".2")
{
entry:
  %".4" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".5" = load i8*, i8** %".4"
  %".6" = bitcast i8* %".5" to {i64, i64, {i32, i8*}**}*
  %".7" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".6", i32 0, i32 0
  %".8" = load i64, i64* %".7"
  %".9" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".6", i32 0, i32 1
  %".10" = load i64, i64* %".9"
  %".11" = icmp eq i64 %".8", %".10"
  br i1 %".11", label %"grow", label %"do_append"
grow:
  %".13" = icmp eq i64 %".10", 0
  %".14" = mul i64 %".10", 2
  %".15" = select  i1 %".13", i64 4, i64 %".14"
  %".16" = mul i64 %".15", 8
  %".17" = call i8* @"malloc"(i64 %".16")
  %".18" = icmp sgt i64 %".10", 0
  br i1 %".18", label %"grow_copy", label %"grow_after_copy"
do_append:
  %".32" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".6", i32 0, i32 2
  %".33" = load {i32, i8*}**, {i32, i8*}*** %".32"
  %".34" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".6", i32 0, i32 0
  %".35" = load i64, i64* %".34"
  %".36" = getelementptr {i32, i8*}*, {i32, i8*}** %".33", i64 %".35"
  store {i32, i8*}* %".2", {i32, i8*}** %".36"
  %".38" = add i64 %".35", 1
  %".39" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".6", i32 0, i32 0
  store i64 %".38", i64* %".39"
  ret {i32, i8*}* %".1"
grow_copy:
  %".20" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".6", i32 0, i32 2
  %".21" = load {i32, i8*}**, {i32, i8*}*** %".20"
  %".22" = bitcast {i32, i8*}** %".21" to i8*
  %".23" = mul i64 %".10", 8
  call void @"llvm.memcpy.p0i8.p0i8.i64"(i8* %".17", i8* %".22", i64 %".23", i1 0)
  br label %"grow_after_copy"
grow_after_copy:
  %".26" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".6", i32 0, i32 1
  store i64 %".15", i64* %".26"
  %".28" = bitcast i8* %".17" to {i32, i8*}**
  %".29" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".6", i32 0, i32 2
  store {i32, i8*}** %".28", {i32, i8*}*** %".29"
  br label %"do_append"
}

define {i32, i8*}* @"list_append"({i32, i8*}* %".1", {i32, i8*}* %".2")
{
entry:
  %".4" = getelementptr [7 x i8], [7 x i8]* @"str.append", i32 0, i32 0
  call void @"pyobj_require_tag"({i32, i8*}* %".1", i64 16, i8* %".4")
  %".6" = call {i32, i8*}* @"pyobj_push"({i32, i8*}* %".1", {i32, i8*}* %".2")
  ret {i32, i8*}* %".6"
}

@"str.append" = constant [7 x i8] c"append\00"
define i64 @"list_length"({i32, i8*}* %".1")
{
entry:
  %".3" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".4" = load i8*, i8** %".3"
  %".5" = bitcast i8* %".4" to {i64, i64, {i32, i8*}**}*
  %".6" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".5", i32 0, i32 0
  %".7" = load i64, i64* %".6"
  ret i64 %".7"
}

define i64 @"pyobj_iter_len"({i32, i8*}* %".1")
{
entry:
  %".3" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 0
  %".4" = load i32, i32* %".3"
  %".5" = icmp eq i32 %".4", 2
  br i1 %".5", label %"str_len_case", label %"list_len_case"
str_len_case:
  %".7" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".8" = load i8*, i8** %".7"
  %".9" = bitcast i8* %".8" to {i32, i8*}*
  %".10" = getelementptr {i32, i8*}, {i32, i8*}* %".9", i32 0, i32 0
  %".11" = load i32, i32* %".10"
  %".12" = sext i32 %".11" to i64
  ret i64 %".12"
list_len_case:
  %".14" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".15" = load i8*, i8** %".14"
  %".16" = bitcast i8* %".15" to {i64, i64, {i32, i8*}**}*
  %".17" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".16", i32 0, i32 0
  %".18" = load i64, i64* %".17"
  ret i64 %".18"
}

define {i32, i8*}* @"list_get"({i32, i8*}* %".1", {i32, i8*}* %".2")
{
entry:
  %".4" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".5" = load i8*, i8** %".4"
  %".6" = bitcast i8* %".5" to {i64, i64, {i32, i8*}**}*
  %".7" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".6", i32 0, i32 0
  %".8" = load i64, i64* %".7"
  %".9" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 1
  %".10" = load i8*, i8** %".9"
  %".11" = bitcast i8* %".10" to i64*
  %".12" = load i64, i64* %".11"
  %".13" = icmp slt i64 %".12", 0
  br i1 %".13", label %"negative", label %"bounds"
bounds:
  %".17" = phi  i64 [%".12", %"entry"], [%".15", %"negative"]
  %".18" = icmp sge i64 %".17", 0
  %".19" = icmp slt i64 %".17", %".8"
  %".20" = and i1 %".18", %".19"
  br i1 %".20", label %"ok", label %"index_error"
negative:
  %".15" = add i64 %".12", %".8"
  br label %"bounds"
ok:
  %".25" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".6", i32 0, i32 2
  %".26" = load {i32, i8*}**, {i32, i8*}*** %".25"
  %".27" = getelementptr {i32, i8*}*, {i32, i8*}** %".26", i64 %".17"
  %".28" = load {i32, i8*}*, {i32, i8*}** %".27"
  ret {i32, i8*}* %".28"
index_error:
  %".22" = getelementptr [36 x i8], [36 x i8]* @"str.IndexError_3a_20list_20index_20out_20of_20range", i32 0, i32 0
  call void @"silu_panic"(i8* %".22")
  unreachable
}

@"str.IndexError_3a_20list_20index_20out_20of_20range" = constant [36 x i8] c"IndexError: list index out of range\00"
define void @"list_set"({i32, i8*}* %".1", {i32, i8*}* %".2", {i32, i8*}* %".3")
{
entry:
  %".5" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".6" = load i8*, i8** %".5"
  %".7" = bitcast i8* %".6" to {i64, i64, {i32, i8*}**}*
  %".8" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".7", i32 0, i32 0
  %".9" = load i64, i64* %".8"
  %".10" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 1
  %".11" = load i8*, i8** %".10"
  %".12" = bitcast i8* %".11" to i64*
  %".13" = load i64, i64* %".12"
  %".14" = icmp slt i64 %".13", 0
  br i1 %".14", label %"negative", label %"bounds"
negative:
  %".16" = add i64 %".13", %".9"
  br label %"bounds"
bounds:
  %".18" = phi  i64 [%".13", %"entry"], [%".16", %"negative"]
  %".19" = icmp sge i64 %".18", 0
  %".20" = icmp slt i64 %".18", %".9"
  %".21" = and i1 %".19", %".20"
  br i1 %".21", label %"ok", label %"index_error"
ok:
  %".26" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".7", i32 0, i32 2
  %".27" = load {i32, i8*}**, {i32, i8*}*** %".26"
  %".28" = getelementptr {i32, i8*}*, {i32, i8*}** %".27", i64 %".18"
  store {i32, i8*}* %".3", {i32, i8*}** %".28"
  ret void
index_error:
  %".23" = getelementptr [47 x i8], [47 x i8]* @"str.IndexError_3a_20list_20assignment_20index_20out_20of_20range", i32 0, i32 0
  call void @"silu_panic"(i8* %".23")
  unreachable
}

@"str.IndexError_3a_20list_20assignment_20index_20out_20of_20range" = constant [47 x i8] c"IndexError: list assignment index out of range\00"
define {i32, i8*}* @"pyobj_len"({i32, i8*}* %".1")
{
entry:
  %".3" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 0
  %".4" = load i32, i32* %".3"
  %".5" = icmp eq i32 %".4", 4
  %".6" = icmp eq i32 %".4", 8
  %".7" = or i1 %".5", %".6"
  %".8" = icmp eq i32 %".4", 9
  %".9" = or i1 %".7", %".8"
  br i1 %".9", label %"len_list", label %"str_check"
len_list:
  %".11" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".12" = load i8*, i8** %".11"
  %".13" = bitcast i8* %".12" to {i64, i64, {i32, i8*}**}*
  %".14" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".13", i32 0, i32 0
  %".15" = load i64, i64* %".14"
  %".16" = call {i32, i8*}* @"create_int"(i64 %".15")
  ret {i32, i8*}* %".16"
str_check:
  %".18" = icmp eq i32 %".4", 2
  br i1 %".18", label %"len_str", label %"dict_check"
len_str:
  %".20" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".21" = load i8*, i8** %".20"
  %".22" = bitcast i8* %".21" to {i32, i8*}*
  %".23" = getelementptr {i32, i8*}, {i32, i8*}* %".22", i32 0, i32 0
  %".24" = load i32, i32* %".23"
  %".25" = sext i32 %".24" to i64
  %".26" = call {i32, i8*}* @"create_int"(i64 %".25")
  ret {i32, i8*}* %".26"
dict_check:
  %".28" = icmp eq i32 %".4", 5
  br i1 %".28", label %"len_dict", label %"error"
len_dict:
  %".30" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".31" = load i8*, i8** %".30"
  %".32" = bitcast i8* %".31" to {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}*
  %".33" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".32", i32 0, i32 0
  %".34" = load i64, i64* %".33"
  %".35" = call {i32, i8*}* @"create_int"(i64 %".34")
  ret {i32, i8*}* %".35"
error:
  ret {i32, i8*}* null
}

define i64 @"pyobj_utf8_cp_count"(i8* %".1", i64 %".2")
{
pucc_entry:
  %"pucc_i" = alloca i64
  %"pucc_n" = alloca i64
  store i64 0, i64* %"pucc_i"
  store i64 0, i64* %"pucc_n"
  br label %"pucc_cond"
pucc_cond:
  %".7" = load i64, i64* %"pucc_i"
  %".8" = icmp slt i64 %".7", %".2"
  br i1 %".8", label %"pucc_body", label %"pucc_done"
pucc_body:
  %".10" = getelementptr i8, i8* %".1", i64 %".7"
  %".11" = load i8, i8* %".10"
  %".12" = and i8 %".11", 192
  %".13" = icmp ne i8 %".12", 128
  %".14" = load i64, i64* %"pucc_n"
  %".15" = add i64 %".14", 1
  %".16" = load i64, i64* %"pucc_n"
  %".17" = select  i1 %".13", i64 %".15", i64 %".16"
  store i64 %".17", i64* %"pucc_n"
  %".19" = add i64 %".7", 1
  store i64 %".19", i64* %"pucc_i"
  br label %"pucc_cond"
pucc_done:
  %".22" = load i64, i64* %"pucc_n"
  ret i64 %".22"
}

@"pyoff_tab" = global [1024 x {i8*, i64, i64, i8*}] zeroinitializer
define {i8*, i64} @"pystr_cp_entry"(i8* %".1", i64 %".2")
{
pce_entry:
  br label %"pce_hash"
pce_hash:
  %".5" = ptrtoint i8* %".1" to i64
  %".6" = lshr i64 %".5", 4
  %".7" = lshr i64 %".5", 18
  %".8" = xor i64 %".6", %".7"
  %".9" = and i64 %".8", 1023
  %"pce_base" = alloca i64
  %"pce_try" = alloca i64
  store i64 %".9", i64* %"pce_base"
  store i64 0, i64* %"pce_try"
  br label %"pce_cond"
pce_cond:
  %".13" = load i64, i64* %"pce_try"
  %".14" = icmp slt i64 %".13", 8
  br i1 %".14", label %"pce_body", label %"pce_build"
pce_body:
  %".16" = load i64, i64* %"pce_base"
  %".17" = add i64 %".16", %".13"
  %".18" = and i64 %".17", 1023
  %".19" = trunc i64 %".18" to i32
  %".20" = getelementptr [1024 x {i8*, i64, i64, i8*}], [1024 x {i8*, i64, i64, i8*}]* @"pyoff_tab", i32 0, i32 %".19"
  %".21" = getelementptr {i8*, i64, i64, i8*}, {i8*, i64, i64, i8*}* %".20", i32 0, i32 0
  %".22" = load i8*, i8** %".21"
  %".23" = icmp eq i8* %".22", %".1"
  br i1 %".23", label %"pce_valid", label %"pce_chknull"
pce_chknull:
  %".25" = icmp eq i8* %".22", null
  br i1 %".25", label %"pce_build", label %"pce_adv"
pce_valid:
  %".27" = getelementptr {i8*, i64, i64, i8*}, {i8*, i64, i64, i8*}* %".20", i32 0, i32 1
  %".28" = load i64, i64* %".27"
  %".29" = icmp eq i64 %".28", %".2"
  br i1 %".29", label %"pce_load", label %"pce_build"
pce_load:
  %".31" = getelementptr {i8*, i64, i64, i8*}, {i8*, i64, i64, i8*}* %".20", i32 0, i32 3
  %".32" = load i8*, i8** %".31"
  %".33" = getelementptr {i8*, i64, i64, i8*}, {i8*, i64, i64, i8*}* %".20", i32 0, i32 2
  %".34" = load i64, i64* %".33"
  %".35" = insertvalue {i8*, i64} undef, i8* %".32", 0
  %".36" = insertvalue {i8*, i64} %".35", i64 %".34", 1
  ret {i8*, i64} %".36"
pce_adv:
  %".38" = add i64 %".13", 1
  store i64 %".38", i64* %"pce_try"
  br label %"pce_cond"
pce_build:
  %".41" = call i64 @"pyobj_utf8_cp_count"(i8* %".1", i64 %".2")
  %".42" = add i64 %".41", 1
  %".43" = mul i64 %".42", 8
  %".44" = call i8* @"malloc"(i64 %".43")
  %".45" = bitcast i8* %".44" to i64*
  %"pce_wi" = alloca i64
  %"pce_wo" = alloca i64
  store i64 0, i64* %"pce_wi"
  store i64 0, i64* %"pce_wo"
  br label %"pce_wcond"
pce_wcond:
  %".49" = load i64, i64* %"pce_wo"
  %".50" = icmp slt i64 %".49", %".2"
  br i1 %".50", label %"pce_wbody", label %"pce_wdone"
pce_wbody:
  %".52" = getelementptr i8, i8* %".1", i64 %".49"
  %".53" = load i8, i8* %".52"
  %".54" = and i8 %".53", 192
  %".55" = icmp ne i8 %".54", 128
  br i1 %".55", label %"pce_wstore", label %"pce_wadv"
pce_wstore:
  %".57" = load i64, i64* %"pce_wi"
  %".58" = getelementptr i64, i64* %".45", i64 %".57"
  store i64 %".49", i64* %".58"
  %".60" = load i64, i64* %"pce_wi"
  %".61" = add i64 %".60", 1
  store i64 %".61", i64* %"pce_wi"
  br label %"pce_wadv"
pce_wadv:
  %".64" = add i64 %".49", 1
  store i64 %".64", i64* %"pce_wo"
  br label %"pce_wcond"
pce_wdone:
  %".67" = load i64, i64* %"pce_wi"
  %".68" = getelementptr i64, i64* %".45", i64 %".67"
  store i64 %".49", i64* %".68"
  br label %"pce_insert"
pce_insert:
  %".71" = load i64, i64* %"pce_base"
  %".72" = trunc i64 %".71" to i32
  %".73" = getelementptr [1024 x {i8*, i64, i64, i8*}], [1024 x {i8*, i64, i64, i8*}]* @"pyoff_tab", i32 0, i32 %".72"
  %".74" = getelementptr {i8*, i64, i64, i8*}, {i8*, i64, i64, i8*}* %".73", i32 0, i32 0
  store i8* %".1", i8** %".74"
  %".76" = getelementptr {i8*, i64, i64, i8*}, {i8*, i64, i64, i8*}* %".73", i32 0, i32 1
  store i64 %".2", i64* %".76"
  %".78" = getelementptr {i8*, i64, i64, i8*}, {i8*, i64, i64, i8*}* %".73", i32 0, i32 2
  store i64 %".41", i64* %".78"
  %".80" = getelementptr {i8*, i64, i64, i8*}, {i8*, i64, i64, i8*}* %".73", i32 0, i32 3
  store i8* %".44", i8** %".80"
  %".82" = insertvalue {i8*, i64} undef, i8* %".44", 0
  %".83" = insertvalue {i8*, i64} %".82", i64 %".41", 1
  ret {i8*, i64} %".83"
}

define i64 @"pyobj_len_raw"({i32, i8*}* %".1")
{
rlr_entry:
  %".3" = icmp eq {i32, i8*}* %".1", null
  br i1 %".3", label %"rlr_none", label %"rlr_tag"
rlr_list:
  %".16" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".17" = load i8*, i8** %".16"
  %".18" = bitcast i8* %".17" to {i64, i64, {i32, i8*}**}*
  %".19" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".18", i32 0, i32 0
  %".20" = load i64, i64* %".19"
  ret i64 %".20"
rlr_str_chk:
  %".22" = icmp eq i32 %".9", 2
  br i1 %".22", label %"rlr_str", label %"rlr_dict_chk"
rlr_str:
  %".24" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".25" = load i8*, i8** %".24"
  %".26" = bitcast i8* %".25" to {i32, i8*}*
  %".27" = getelementptr {i32, i8*}, {i32, i8*}* %".26", i32 0, i32 0
  %".28" = load i32, i32* %".27"
  %".29" = sext i32 %".28" to i64
  %".30" = getelementptr {i32, i8*}, {i32, i8*}* %".26", i32 0, i32 1
  %".31" = load i8*, i8** %".30"
  %".32" = call {i8*, i64} @"pystr_cp_entry"(i8* %".31", i64 %".29")
  %".33" = extractvalue {i8*, i64} %".32", 1
  ret i64 %".33"
rlr_dict_chk:
  %".35" = icmp eq i32 %".9", 5
  br i1 %".35", label %"rlr_dict", label %"rlr_bad"
rlr_dict:
  %".37" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".38" = load i8*, i8** %".37"
  %".39" = bitcast i8* %".38" to {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}*
  %".40" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".39", i32 0, i32 0
  %".41" = load i64, i64* %".40"
  ret i64 %".41"
rlr_none:
  %".5" = getelementptr [50 x i8], [50 x i8]* @"str.TypeError_3a_20object_20of_20type_20_27NoneType_27_20has_20no_20len_28_29", i32 0, i32 0
  call void @"silu_panic"(i8* %".5")
  unreachable
rlr_tag:
  %".8" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 0
  %".9" = load i32, i32* %".8"
  %".10" = icmp eq i32 %".9", 4
  %".11" = icmp eq i32 %".9", 8
  %".12" = or i1 %".10", %".11"
  %".13" = icmp eq i32 %".9", 9
  %".14" = or i1 %".12", %".13"
  br i1 %".14", label %"rlr_list", label %"rlr_str_chk"
rlr_bad:
  %".43" = getelementptr [44 x i8], [44 x i8]* @"str.TypeError_3a_20object_20of_20type_20_27_25s_27_20has_20no_20len_28_29", i32 0, i32 0
  %".44" = getelementptr [1 x i8], [1 x i8]* @"str.", i32 0, i32 0
  call void @"pyobj_panic_fmt"({i32, i8*}* %".1", i8* %".43", i8* %".44")
  unreachable
}

@"str.TypeError_3a_20object_20of_20type_20_27NoneType_27_20has_20no_20len_28_29" = constant [50 x i8] c"TypeError: object of type 'NoneType' has no len()\00"
@"str.TypeError_3a_20object_20of_20type_20_27_25s_27_20has_20no_20len_28_29" = constant [44 x i8] c"TypeError: object of type '%s' has no len()\00"
define i1 @"pyobj_truthy"({i32, i8*}* %".1")
{
entry:
  %".3" = icmp eq {i32, i8*}* %".1", null
  br i1 %".3", label %"truthy_false", label %"dispatch"
dispatch:
  %".5" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 0
  %".6" = load i32, i32* %".5"
  switch i32 %".6", label %"truthy_true" [i32 0, label %"truthy_int" i32 1, label %"truthy_float" i32 2, label %"truthy_str" i32 3, label %"truthy_int" i32 4, label %"truthy_list" i32 8, label %"truthy_list" i32 9, label %"truthy_list" i32 5, label %"truthy_dict"]
truthy_int:
  %".8" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".9" = load i8*, i8** %".8"
  %".10" = bitcast i8* %".9" to i64*
  %".11" = load i64, i64* %".10"
  %".12" = icmp ne i64 %".11", 0
  ret i1 %".12"
truthy_float:
  %".14" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".15" = load i8*, i8** %".14"
  %".16" = bitcast i8* %".15" to double*
  %".17" = load double, double* %".16"
  %".18" = bitcast i8* %".15" to i64*
  %".19" = load i64, i64* %".18"
  %".20" = sitofp i64 %".19" to double
  %".21" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 0
  %".22" = load i32, i32* %".21"
  %".23" = icmp eq i32 %".22", 1
  %".24" = select  i1 %".23", double %".17", double %".20"
  %".25" = fcmp une double %".24",              0x0
  ret i1 %".25"
truthy_str:
  %".27" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".28" = load i8*, i8** %".27"
  %".29" = bitcast i8* %".28" to {i32, i8*}*
  %".30" = getelementptr {i32, i8*}, {i32, i8*}* %".29", i32 0, i32 0
  %".31" = load i32, i32* %".30"
  %".32" = icmp ne i32 %".31", 0
  ret i1 %".32"
truthy_list:
  %".34" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".35" = load i8*, i8** %".34"
  %".36" = bitcast i8* %".35" to {i64, i64, {i32, i8*}**}*
  %".37" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".36", i32 0, i32 0
  %".38" = load i64, i64* %".37"
  %".39" = icmp ne i64 %".38", 0
  ret i1 %".39"
truthy_dict:
  %".41" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".42" = load i8*, i8** %".41"
  %".43" = bitcast i8* %".42" to {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}*
  %".44" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".43", i32 0, i32 0
  %".45" = load i64, i64* %".44"
  %".46" = icmp ne i64 %".45", 0
  ret i1 %".46"
truthy_true:
  ret i1 1
truthy_false:
  ret i1 0
}

define i1 @"pyobj_dict_eq"({i32, i8*}* %".1", {i32, i8*}* %".2")
{
entry:
  %".4" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".5" = load i8*, i8** %".4"
  %".6" = bitcast i8* %".5" to {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}*
  %".7" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".6", i32 0, i32 0
  %".8" = load i64, i64* %".7"
  %".9" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".6", i32 0, i32 1
  %".10" = load i64, i64* %".9"
  %".11" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".6", i32 0, i32 2
  %".12" = load i64, i64* %".11"
  %".13" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".6", i32 0, i32 3
  %".14" = load i64*, i64** %".13"
  %".15" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".6", i32 0, i32 4
  %".16" = load [0 x {{i32, i8*}*, {i32, i8*}*}]*, [0 x {{i32, i8*}*, {i32, i8*}*}]** %".15"
  %".17" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 1
  %".18" = load i8*, i8** %".17"
  %".19" = bitcast i8* %".18" to {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}*
  %".20" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".19", i32 0, i32 0
  %".21" = load i64, i64* %".20"
  %".22" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".19", i32 0, i32 1
  %".23" = load i64, i64* %".22"
  %".24" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".19", i32 0, i32 2
  %".25" = load i64, i64* %".24"
  %".26" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".19", i32 0, i32 3
  %".27" = load i64*, i64** %".26"
  %".28" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".19", i32 0, i32 4
  %".29" = load [0 x {{i32, i8*}*, {i32, i8*}*}]*, [0 x {{i32, i8*}*, {i32, i8*}*}]** %".28"
  %".30" = icmp eq i64 %".8", %".21"
  br i1 %".30", label %"de_len_ok", label %"de_false"
de_len_ok:
  %"de_i" = alloca i64
  %"de_slot" = alloca i64
  store i64 0, i64* %"de_i"
  br label %"de_cond"
de_cond:
  %".34" = load i64, i64* %"de_i"
  %".35" = icmp slt i64 %".34", %".10"
  br i1 %".35", label %"de_body", label %"de_true"
de_body:
  %".37" = load i64, i64* %"de_i"
  %".38" = getelementptr [0 x {{i32, i8*}*, {i32, i8*}*}], [0 x {{i32, i8*}*, {i32, i8*}*}]* %".16", i32 0, i64 %".37"
  %".39" = getelementptr {{i32, i8*}*, {i32, i8*}*}, {{i32, i8*}*, {i32, i8*}*}* %".38", i32 0, i32 0
  %".40" = load {i32, i8*}*, {i32, i8*}** %".39"
  %".41" = icmp ne {i32, i8*}* %".40", null
  br i1 %".41", label %"de_live", label %"de_step"
de_live:
  %".43" = call i64 @"dict_find_probe"({i32, i8*}* %".2", {i32, i8*}* %".40", i64* %"de_slot")
  %".44" = icmp sge i64 %".43", 0
  br i1 %".44", label %"de_hit", label %"de_false"
de_hit:
  %".46" = getelementptr {{i32, i8*}*, {i32, i8*}*}, {{i32, i8*}*, {i32, i8*}*}* %".38", i32 0, i32 1
  %".47" = load {i32, i8*}*, {i32, i8*}** %".46"
  %".48" = getelementptr [0 x {{i32, i8*}*, {i32, i8*}*}], [0 x {{i32, i8*}*, {i32, i8*}*}]* %".29", i32 0, i64 %".43"
  %".49" = getelementptr {{i32, i8*}*, {i32, i8*}*}, {{i32, i8*}*, {i32, i8*}*}* %".48", i32 0, i32 1
  %".50" = load {i32, i8*}*, {i32, i8*}** %".49"
  %".51" = call i1 @"pyobj_same_or_eq"({i32, i8*}* %".47", {i32, i8*}* %".50")
  br i1 %".51", label %"de_step", label %"de_false"
de_step:
  %".53" = load i64, i64* %"de_i"
  %".54" = add i64 %".53", 1
  store i64 %".54", i64* %"de_i"
  br label %"de_cond"
de_true:
  ret i1 1
de_false:
  ret i1 0
}

define i1 @"pyobj_fn_eq"({i32, i8*}* %".1", {i32, i8*}* %".2")
{
fn_eq_entry:
  %".4" = call i64 @"pyobj_fn_index"({i32, i8*}* %".1")
  %".5" = call i64 @"pyobj_fn_index"({i32, i8*}* %".2")
  %".6" = icmp eq i64 %".4", %".5"
  br i1 %".6", label %"fn_eq_idx_ok", label %"fn_eq_merge"
fn_eq_idx_ok:
  %".8" = call {i32, i8*}* @"pyobj_fn_self"({i32, i8*}* %".1")
  %".9" = call {i32, i8*}* @"pyobj_fn_self"({i32, i8*}* %".2")
  %".10" = icmp eq {i32, i8*}* %".8", %".9"
  %".11" = icmp eq {i32, i8*}* %".8", null
  %".12" = icmp eq {i32, i8*}* %".9", null
  %".13" = or i1 %".11", %".12"
  br i1 %".13", label %"fn_eq_recv_null", label %"fn_eq_recv_tags"
fn_eq_merge:
  %".28" = phi  i1 [0, %"fn_eq_entry"], [%".10", %"fn_eq_recv_null"], [%".10", %"fn_eq_recv_tags"], [%".26", %"fn_eq_recv_inst"]
  ret i1 %".28"
fn_eq_recv_null:
  br label %"fn_eq_merge"
fn_eq_recv_tags:
  %".16" = getelementptr {i32, i8*}, {i32, i8*}* %".8", i32 0, i32 0
  %".17" = load i32, i32* %".16"
  %".18" = getelementptr {i32, i8*}, {i32, i8*}* %".9", i32 0, i32 0
  %".19" = load i32, i32* %".18"
  %".20" = icmp eq i32 %".17", 6
  %".21" = icmp eq i32 %".19", 6
  %".22" = and i1 %".20", %".21"
  br i1 %".22", label %"fn_eq_recv_inst", label %"fn_eq_merge"
fn_eq_recv_inst:
  %".24" = call i8* @"pyobj_instance_ptr"({i32, i8*}* %".8")
  %".25" = call i8* @"pyobj_instance_ptr"({i32, i8*}* %".9")
  %".26" = icmp eq i8* %".24", %".25"
  br label %"fn_eq_merge"
}

define i1 @"pyobj_float_is_int"(i64 %".1")
{
entry:
  %".3" = lshr i64 %".1", 52
  %".4" = and i64 %".3", 2047
  %".5" = and i64 %".1", 4503599627370495
  %".6" = icmp eq i64 %".4", 0
  %".7" = icmp eq i64 %".5", 0
  %".8" = and i1 %".6", %".7"
  %".9" = sub i64 %".4", 1023
  %".10" = icmp slt i64 %".1", 0
  %".11" = icmp eq i64 %".9", 63
  %".12" = and i1 %".10", %".11"
  %".13" = icmp eq i64 %".5", 0
  %".14" = and i1 %".12", %".13"
  %".15" = icmp sle i64 %".9", 62
  %".16" = or i1 %".15", %".14"
  %".17" = icmp sge i64 %".9", 0
  %".18" = and i1 %".17", %".16"
  %".19" = icmp sle i64 %".9", 52
  %".20" = select  i1 %".19", i64 %".9", i64 52
  %".21" = sub i64 52, %".20"
  %".22" = select  i1 %".18", i64 %".21", i64 0
  %".23" = shl i64 1, %".22"
  %".24" = sub i64 %".23", 1
  %".25" = and i64 %".5", %".24"
  %".26" = icmp eq i64 %".25", 0
  %".27" = and i1 %".18", %".26"
  %".28" = or i1 %".27", %".8"
  ret i1 %".28"
}

define i1 @"pyobj_deep_eq"({i32, i8*}* %".1", {i32, i8*}* %".2")
{
entry:
  %".4" = icmp eq {i32, i8*}* %".1", null
  %".5" = icmp eq {i32, i8*}* %".2", null
  %".6" = and i1 %".4", %".5"
  %".7" = or i1 %".4", %".5"
  br i1 %".7", label %"null_check", label %"tag_check"
dispatch:
  %".28" = icmp eq i32 %".11", 0
  %".29" = icmp eq i32 %".11", 1
  %".30" = icmp eq i32 %".11", 3
  %".31" = or i1 %".29", %".30"
  %".32" = or i1 %".28", %".31"
  %".33" = icmp eq i32 %".11", 2
  %".34" = icmp eq i32 %".11", 4
  %".35" = icmp eq i32 %".11", 9
  %".36" = or i1 %".34", %".35"
  br i1 %".32", label %"num_check", label %"str_check"
num_check:
  %".38" = icmp eq i32 %".11", 1
  %".39" = icmp eq i32 %".13", 1
  %".40" = or i1 %".38", %".39"
  %".41" = and i1 %".38", %".39"
  br i1 %".40", label %"num_float_gate", label %"num_int"
num_float:
  %".44" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".45" = load i8*, i8** %".44"
  %".46" = bitcast i8* %".45" to double*
  %".47" = load double, double* %".46"
  %".48" = bitcast i8* %".45" to i64*
  %".49" = load i64, i64* %".48"
  %".50" = sitofp i64 %".49" to double
  %".51" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 0
  %".52" = load i32, i32* %".51"
  %".53" = icmp eq i32 %".52", 1
  %".54" = select  i1 %".53", double %".47", double %".50"
  %".55" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 1
  %".56" = load i8*, i8** %".55"
  %".57" = bitcast i8* %".56" to double*
  %".58" = load double, double* %".57"
  %".59" = bitcast i8* %".56" to i64*
  %".60" = load i64, i64* %".59"
  %".61" = sitofp i64 %".60" to double
  %".62" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 0
  %".63" = load i32, i32* %".62"
  %".64" = icmp eq i32 %".63", 1
  %".65" = select  i1 %".64", double %".58", double %".61"
  %".66" = fcmp oeq double %".54", %".65"
  ret i1 %".66"
num_int:
  %".85" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".86" = load i8*, i8** %".85"
  %".87" = bitcast i8* %".86" to i64*
  %".88" = load i64, i64* %".87"
  %".89" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 1
  %".90" = load i8*, i8** %".89"
  %".91" = bitcast i8* %".90" to i64*
  %".92" = load i64, i64* %".91"
  %".93" = icmp eq i64 %".88", %".92"
  ret i1 %".93"
str_check:
  br i1 %".33", label %"str_body", label %"list_check"
str_body:
  %".96" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".97" = load i8*, i8** %".96"
  %".98" = bitcast i8* %".97" to {i32, i8*}*
  %".99" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 1
  %".100" = load i8*, i8** %".99"
  %".101" = bitcast i8* %".100" to {i32, i8*}*
  %".102" = getelementptr {i32, i8*}, {i32, i8*}* %".98", i32 0, i32 0
  %".103" = load i32, i32* %".102"
  %".104" = getelementptr {i32, i8*}, {i32, i8*}* %".101", i32 0, i32 0
  %".105" = load i32, i32* %".104"
  %".106" = getelementptr {i32, i8*}, {i32, i8*}* %".98", i32 0, i32 1
  %".107" = load i8*, i8** %".106"
  %".108" = getelementptr {i32, i8*}, {i32, i8*}* %".101", i32 0, i32 1
  %".109" = load i8*, i8** %".108"
  %".110" = icmp eq i32 %".103", %".105"
  br i1 %".110", label %"str_cmp", label %"eq_false"
list_check:
  %".116" = icmp eq i32 %".11", 6
  br i1 %".36", label %"list_body", label %"inst_gate"
list_body:
  %".131" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".132" = load i8*, i8** %".131"
  %".133" = bitcast i8* %".132" to {i64, i64, {i32, i8*}**}*
  %".134" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 1
  %".135" = load i8*, i8** %".134"
  %".136" = bitcast i8* %".135" to {i64, i64, {i32, i8*}**}*
  %".137" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".133", i32 0, i32 0
  %".138" = load i64, i64* %".137"
  %".139" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".136", i32 0, i32 0
  %".140" = load i64, i64* %".139"
  %".141" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".133", i32 0, i32 2
  %".142" = load {i32, i8*}**, {i32, i8*}*** %".141"
  %".143" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".136", i32 0, i32 2
  %".144" = load {i32, i8*}**, {i32, i8*}*** %".143"
  %".145" = icmp eq i64 %".138", %".140"
  br i1 %".145", label %"list_len_bad", label %"eq_false"
list_len_bad:
  %"deep_diff" = alloca i1
  store i1 0, i1* %"deep_diff"
  %"deep_i" = alloca i64
  store i64 0, i64* %"deep_i"
  br label %"deep_cond"
eq_false:
  ret i1 0
tag_check:
  %".10" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 0
  %".11" = load i32, i32* %".10"
  %".12" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 0
  %".13" = load i32, i32* %".12"
  %".14" = icmp eq i32 %".11", %".13"
  %".15" = icmp eq i32 %".11", 0
  %".16" = icmp eq i32 %".11", 1
  %".17" = icmp eq i32 %".11", 3
  %".18" = or i1 %".16", %".17"
  %".19" = or i1 %".15", %".18"
  %".20" = icmp eq i32 %".13", 0
  %".21" = icmp eq i32 %".13", 1
  %".22" = icmp eq i32 %".13", 3
  %".23" = or i1 %".21", %".22"
  %".24" = or i1 %".20", %".23"
  %".25" = and i1 %".19", %".24"
  %".26" = or i1 %".14", %".25"
  br i1 %".26", label %"dispatch", label %"eq_false"
null_check:
  ret i1 %".6"
num_float_gate:
  br i1 %".41", label %"num_float", label %"num_mixed"
num_mixed:
  %".68" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".69" = load i8*, i8** %".68"
  %".70" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 1
  %".71" = load i8*, i8** %".70"
  %".72" = select  i1 %".38", i8* %".69", i8* %".71"
  %".73" = bitcast i8* %".72" to i64*
  %".74" = load i64, i64* %".73"
  %".75" = call i1 @"pyobj_float_is_int"(i64 %".74")
  br i1 %".75", label %"num_float_as_int", label %"eq_false"
num_float_as_int:
  %".77" = bitcast i8* %".72" to double*
  %".78" = load double, double* %".77"
  %".79" = select  i1 %".38", i8* %".71", i8* %".69"
  %".80" = bitcast i8* %".79" to i64*
  %".81" = load i64, i64* %".80"
  %".82" = fptosi double %".78" to i64
  %".83" = icmp eq i64 %".82", %".81"
  ret i1 %".83"
str_cmp:
  %".112" = sext i32 %".103" to i64
  %".113" = call i32 @"memcmp"(i8* %".107", i8* %".109", i64 %".112")
  %".114" = icmp eq i32 %".113", 0
  ret i1 %".114"
inst_body:
  %".127" = call i8* @"pyobj_instance_ptr"({i32, i8*}* %".1")
  %".128" = call i8* @"pyobj_instance_ptr"({i32, i8*}* %".2")
  %".129" = icmp eq i8* %".127", %".128"
  ret i1 %".129"
inst_gate:
  %".118" = icmp eq i32 %".11", 5
  br i1 %".116", label %"inst_body", label %"dict_gate"
dict_gate:
  %".120" = icmp eq i32 %".11", 7
  br i1 %".118", label %"dict_eq", label %"fn_gate"
dict_eq:
  %".122" = call i1 @"pyobj_dict_eq"({i32, i8*}* %".1", {i32, i8*}* %".2")
  ret i1 %".122"
fn_gate:
  br i1 %".120", label %"fn_eq", label %"eq_false"
fn_eq:
  %".125" = call i1 @"pyobj_fn_eq"({i32, i8*}* %".1", {i32, i8*}* %".2")
  ret i1 %".125"
deep_cond:
  %".150" = load i64, i64* %"deep_i"
  %".151" = icmp slt i64 %".150", %".138"
  br i1 %".151", label %"deep_body", label %"deep_after"
deep_body:
  %".153" = getelementptr {i32, i8*}*, {i32, i8*}** %".142", i64 %".150"
  %".154" = load {i32, i8*}*, {i32, i8*}** %".153"
  %".155" = getelementptr {i32, i8*}*, {i32, i8*}** %".144", i64 %".150"
  %".156" = load {i32, i8*}*, {i32, i8*}** %".155"
  %".157" = call i1 @"pyobj_same_or_eq"({i32, i8*}* %".154", {i32, i8*}* %".156")
  %".158" = xor i1 %".157", -1
  br i1 %".158", label %"deep_set_diff", label %"deep_next"
deep_after:
  %".165" = load i1, i1* %"deep_diff"
  %".166" = xor i1 %".165", -1
  ret i1 %".166"
deep_set_diff:
  store i1 1, i1* %"deep_diff"
  br label %"deep_next"
deep_next:
  %".162" = add i64 %".150", 1
  store i64 %".162", i64* %"deep_i"
  br label %"deep_cond"
}

define i1 @"pyobj_same_or_eq"({i32, i8*}* %".1", {i32, i8*}* %".2")
{
entry:
  %".4" = icmp eq {i32, i8*}* %".1", %".2"
  br i1 %".4", label %"same", label %"cmp"
same:
  ret i1 1
cmp:
  %".7" = call i1 @"pyobj_deep_eq"({i32, i8*}* %".1", {i32, i8*}* %".2")
  ret i1 %".7"
}

define i64 @"pyobj_list_cmp"({i32, i8*}* %".1", {i32, i8*}* %".2")
{
entry:
  %".4" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".5" = load i8*, i8** %".4"
  %".6" = bitcast i8* %".5" to {i64, i64, {i32, i8*}**}*
  %".7" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 1
  %".8" = load i8*, i8** %".7"
  %".9" = bitcast i8* %".8" to {i64, i64, {i32, i8*}**}*
  %".10" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".6", i32 0, i32 0
  %".11" = load i64, i64* %".10"
  %".12" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".9", i32 0, i32 0
  %".13" = load i64, i64* %".12"
  %".14" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".6", i32 0, i32 2
  %".15" = load {i32, i8*}**, {i32, i8*}*** %".14"
  %".16" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".9", i32 0, i32 2
  %".17" = load {i32, i8*}**, {i32, i8*}*** %".16"
  %"lc_i" = alloca i64
  store i64 0, i64* %"lc_i"
  br label %"lc_cond"
lc_cond:
  %".20" = load i64, i64* %"lc_i"
  %".21" = icmp slt i64 %".11", %".13"
  %".22" = select  i1 %".21", i64 %".11", i64 %".13"
  %".23" = icmp slt i64 %".20", %".22"
  br i1 %".23", label %"lc_body", label %"lc_after"
lc_body:
  %".25" = getelementptr {i32, i8*}*, {i32, i8*}** %".15", i64 %".20"
  %".26" = load {i32, i8*}*, {i32, i8*}** %".25"
  %".27" = getelementptr {i32, i8*}*, {i32, i8*}** %".17", i64 %".20"
  %".28" = load {i32, i8*}*, {i32, i8*}** %".27"
  %".29" = call i1 @"pyobj_same_or_eq"({i32, i8*}* %".26", {i32, i8*}* %".28")
  br i1 %".29", label %"lc_step", label %"lc_neq"
lc_step:
  %".114" = add i64 %".20", 1
  store i64 %".114", i64* %"lc_i"
  br label %"lc_cond"
lc_after:
  %".117" = icmp slt i64 %".11", %".13"
  %".118" = icmp sgt i64 %".11", %".13"
  %".119" = select  i1 %".118", i64 1, i64 0
  %".120" = select  i1 %".117", i64 -1, i64 %".119"
  ret i64 %".120"
lc_neq:
  %".31" = getelementptr {i32, i8*}, {i32, i8*}* %".26", i32 0, i32 0
  %".32" = load i32, i32* %".31"
  %".33" = getelementptr {i32, i8*}, {i32, i8*}* %".28", i32 0, i32 0
  %".34" = load i32, i32* %".33"
  %".35" = icmp eq i32 %".32", %".34"
  %".36" = icmp eq i32 %".32", 4
  %".37" = icmp eq i32 %".32", 9
  %".38" = or i1 %".36", %".37"
  %".39" = and i1 %".35", %".38"
  %".40" = icmp eq i32 %".32", 0
  %".41" = icmp eq i32 %".32", 1
  %".42" = icmp eq i32 %".32", 3
  %".43" = or i1 %".41", %".42"
  %".44" = or i1 %".40", %".43"
  %".45" = icmp eq i32 %".34", 0
  %".46" = icmp eq i32 %".34", 1
  %".47" = icmp eq i32 %".34", 3
  %".48" = or i1 %".46", %".47"
  %".49" = or i1 %".45", %".48"
  %".50" = and i1 %".44", %".49"
  %".51" = icmp eq i32 %".32", 2
  %".52" = icmp eq i32 %".34", 2
  %".53" = and i1 %".51", %".52"
  br i1 %".39", label %"lc_as_list", label %"lc_not_list"
lc_as_list:
  %".55" = call i64 @"pyobj_list_cmp"({i32, i8*}* %".26", {i32, i8*}* %".28")
  ret i64 %".55"
lc_not_list:
  br i1 %".50", label %"lc_as_num", label %"lc_not_num"
lc_as_num:
  %".58" = getelementptr {i32, i8*}, {i32, i8*}* %".26", i32 0, i32 1
  %".59" = load i8*, i8** %".58"
  %".60" = bitcast i8* %".59" to double*
  %".61" = load double, double* %".60"
  %".62" = bitcast i8* %".59" to i64*
  %".63" = load i64, i64* %".62"
  %".64" = sitofp i64 %".63" to double
  %".65" = getelementptr {i32, i8*}, {i32, i8*}* %".26", i32 0, i32 0
  %".66" = load i32, i32* %".65"
  %".67" = icmp eq i32 %".66", 1
  %".68" = select  i1 %".67", double %".61", double %".64"
  %".69" = getelementptr {i32, i8*}, {i32, i8*}* %".28", i32 0, i32 1
  %".70" = load i8*, i8** %".69"
  %".71" = bitcast i8* %".70" to double*
  %".72" = load double, double* %".71"
  %".73" = bitcast i8* %".70" to i64*
  %".74" = load i64, i64* %".73"
  %".75" = sitofp i64 %".74" to double
  %".76" = getelementptr {i32, i8*}, {i32, i8*}* %".28", i32 0, i32 0
  %".77" = load i32, i32* %".76"
  %".78" = icmp eq i32 %".77", 1
  %".79" = select  i1 %".78", double %".72", double %".75"
  %".80" = fcmp olt double %".68", %".79"
  %".81" = select  i1 %".80", i64 -1, i64 1
  ret i64 %".81"
lc_not_num:
  br i1 %".53", label %"lc_as_str", label %"lc_bad"
lc_as_str:
  %".84" = getelementptr {i32, i8*}, {i32, i8*}* %".26", i32 0, i32 1
  %".85" = load i8*, i8** %".84"
  %".86" = bitcast i8* %".85" to {i32, i8*}*
  %".87" = getelementptr {i32, i8*}, {i32, i8*}* %".86", i32 0, i32 0
  %".88" = load i32, i32* %".87"
  %".89" = getelementptr {i32, i8*}, {i32, i8*}* %".86", i32 0, i32 1
  %".90" = load i8*, i8** %".89"
  %".91" = getelementptr {i32, i8*}, {i32, i8*}* %".28", i32 0, i32 1
  %".92" = load i8*, i8** %".91"
  %".93" = bitcast i8* %".92" to {i32, i8*}*
  %".94" = getelementptr {i32, i8*}, {i32, i8*}* %".93", i32 0, i32 0
  %".95" = load i32, i32* %".94"
  %".96" = getelementptr {i32, i8*}, {i32, i8*}* %".93", i32 0, i32 1
  %".97" = load i8*, i8** %".96"
  %".98" = icmp slt i32 %".88", %".95"
  %".99" = select  i1 %".98", i32 %".88", i32 %".95"
  %".100" = sext i32 %".99" to i64
  %".101" = call i32 @"memcmp"(i8* %".90", i8* %".97", i64 %".100")
  %".102" = sext i32 %".101" to i64
  %".103" = icmp eq i64 %".102", 0
  %".104" = sext i32 %".88" to i64
  %".105" = sext i32 %".95" to i64
  %".106" = sub i64 %".104", %".105"
  %".107" = select  i1 %".103", i64 %".106", i64 %".102"
  %".108" = icmp slt i64 %".107", 0
  %".109" = select  i1 %".108", i64 -1, i64 1
  ret i64 %".109"
lc_bad:
  %".111" = getelementptr [52 x i8], [52 x i8]* @"str.TypeError_3a_20_27_3c_27_20not_20supported_20between_20these_20operands", i32 0, i32 0
  call void @"silu_panic"(i8* %".111")
  unreachable
}

@"str.TypeError_3a_20_27_3c_27_20not_20supported_20between_20these_20operands" = constant [52 x i8] c"TypeError: '<' not supported between these operands\00"
define {i32, i8*}* @"list_reverse"({i32, i8*}* %".1")
{
entry:
  %".3" = getelementptr [8 x i8], [8 x i8]* @"str.reverse", i32 0, i32 0
  call void @"pyobj_require_tag"({i32, i8*}* %".1", i64 16, i8* %".3")
  %".5" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".6" = load i8*, i8** %".5"
  %".7" = bitcast i8* %".6" to {i64, i64, {i32, i8*}**}*
  %".8" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".7", i32 0, i32 0
  %".9" = load i64, i64* %".8"
  %".10" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".7", i32 0, i32 2
  %".11" = load {i32, i8*}**, {i32, i8*}*** %".10"
  %".12" = sdiv i64 %".9", 2
  %"rev_i" = alloca i64
  store i64 0, i64* %"rev_i"
  br label %"rev_cond"
rev_cond:
  %".15" = load i64, i64* %"rev_i"
  %".16" = icmp slt i64 %".15", %".12"
  br i1 %".16", label %"rev_body", label %"rev_done"
rev_body:
  %".18" = sub i64 %".9", 1
  %".19" = load i64, i64* %"rev_i"
  %".20" = sub i64 %".18", %".19"
  %".21" = load i64, i64* %"rev_i"
  %".22" = getelementptr {i32, i8*}*, {i32, i8*}** %".11", i64 %".21"
  %".23" = getelementptr {i32, i8*}*, {i32, i8*}** %".11", i64 %".20"
  %".24" = load {i32, i8*}*, {i32, i8*}** %".22"
  %".25" = load {i32, i8*}*, {i32, i8*}** %".23"
  store {i32, i8*}* %".25", {i32, i8*}** %".22"
  store {i32, i8*}* %".24", {i32, i8*}** %".23"
  %".28" = load i64, i64* %"rev_i"
  %".29" = add i64 %".28", 1
  store i64 %".29", i64* %"rev_i"
  br label %"rev_cond"
rev_done:
  ret {i32, i8*}* %".1"
}

@"str.reverse" = constant [8 x i8] c"reverse\00"
define {i32, i8*}* @"list_insert"({i32, i8*}* %".1", {i32, i8*}* %".2", {i32, i8*}* %".3")
{
entry:
  %".5" = getelementptr [7 x i8], [7 x i8]* @"str.insert", i32 0, i32 0
  call void @"pyobj_require_tag"({i32, i8*}* %".1", i64 16, i8* %".5")
  call void @"pyobj_int_arg"({i32, i8*}* %".2")
  %".8" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".9" = load i8*, i8** %".8"
  %".10" = bitcast i8* %".9" to {i64, i64, {i32, i8*}**}*
  %".11" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".10", i32 0, i32 0
  %".12" = load i64, i64* %".11"
  %".13" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".10", i32 0, i32 2
  %".14" = load {i32, i8*}**, {i32, i8*}*** %".13"
  %".15" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 1
  %".16" = load i8*, i8** %".15"
  %".17" = bitcast i8* %".16" to i64*
  %".18" = load i64, i64* %".17"
  %".19" = icmp slt i64 %".18", 0
  %".20" = add i64 %".18", %".12"
  %".21" = select  i1 %".19", i64 %".20", i64 %".18"
  %".22" = icmp slt i64 %".21", 0
  %".23" = select  i1 %".22", i64 0, i64 %".21"
  %".24" = icmp sgt i64 %".23", %".12"
  %".25" = select  i1 %".24", i64 %".12", i64 %".23"
  %".26" = add i64 %".12", 1
  %".27" = mul i64 %".26", 8
  %".28" = call i8* @"malloc"(i64 %".27")
  %".29" = bitcast i8* %".28" to {i32, i8*}**
  %"ins1_i" = alloca i64
  store i64 0, i64* %"ins1_i"
  br label %"ins1_cond"
ins1_cond:
  %".32" = load i64, i64* %"ins1_i"
  %".33" = icmp slt i64 %".32", %".25"
  br i1 %".33", label %"ins1_body", label %"ins1_done"
ins1_body:
  %".35" = load i64, i64* %"ins1_i"
  %".36" = getelementptr {i32, i8*}*, {i32, i8*}** %".14", i64 %".35"
  %".37" = load {i32, i8*}*, {i32, i8*}** %".36"
  %".38" = load i64, i64* %"ins1_i"
  %".39" = getelementptr {i32, i8*}*, {i32, i8*}** %".29", i64 %".38"
  store {i32, i8*}* %".37", {i32, i8*}** %".39"
  %".41" = load i64, i64* %"ins1_i"
  %".42" = add i64 %".41", 1
  store i64 %".42", i64* %"ins1_i"
  br label %"ins1_cond"
ins1_done:
  %".45" = getelementptr {i32, i8*}*, {i32, i8*}** %".29", i64 %".25"
  store {i32, i8*}* %".3", {i32, i8*}** %".45"
  %"ins2_i" = alloca i64
  store i64 %".25", i64* %"ins2_i"
  br label %"ins2_cond"
ins2_cond:
  %".49" = load i64, i64* %"ins2_i"
  %".50" = icmp slt i64 %".49", %".12"
  br i1 %".50", label %"ins2_body", label %"ins2_done"
ins2_body:
  %".52" = load i64, i64* %"ins2_i"
  %".53" = add i64 %".52", 1
  %".54" = load i64, i64* %"ins2_i"
  %".55" = getelementptr {i32, i8*}*, {i32, i8*}** %".14", i64 %".54"
  %".56" = load {i32, i8*}*, {i32, i8*}** %".55"
  %".57" = getelementptr {i32, i8*}*, {i32, i8*}** %".29", i64 %".53"
  store {i32, i8*}* %".56", {i32, i8*}** %".57"
  %".59" = load i64, i64* %"ins2_i"
  %".60" = add i64 %".59", 1
  store i64 %".60", i64* %"ins2_i"
  br label %"ins2_cond"
ins2_done:
  %".63" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".10", i32 0, i32 0
  store i64 %".26", i64* %".63"
  %".65" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".10", i32 0, i32 1
  store i64 %".26", i64* %".65"
  %".67" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".10", i32 0, i32 2
  store {i32, i8*}** %".29", {i32, i8*}*** %".67"
  ret {i32, i8*}* %".1"
}

@"str.insert" = constant [7 x i8] c"insert\00"
define {i32, i8*}* @"list_count"({i32, i8*}* %".1", {i32, i8*}* %".2")
{
entry:
  %".4" = getelementptr [6 x i8], [6 x i8]* @"str.count", i32 0, i32 0
  call void @"pyobj_require_tag"({i32, i8*}* %".1", i64 528, i8* %".4")
  %".6" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".7" = load i8*, i8** %".6"
  %".8" = bitcast i8* %".7" to {i64, i64, {i32, i8*}**}*
  %".9" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".8", i32 0, i32 0
  %".10" = load i64, i64* %".9"
  %".11" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".8", i32 0, i32 2
  %".12" = load {i32, i8*}**, {i32, i8*}*** %".11"
  %"count_acc" = alloca i64
  store i64 0, i64* %"count_acc"
  %"cnt_i" = alloca i64
  store i64 0, i64* %"cnt_i"
  br label %"cnt_cond"
cnt_cond:
  %".16" = load i64, i64* %"cnt_i"
  %".17" = icmp slt i64 %".16", %".10"
  br i1 %".17", label %"cnt_body", label %"cnt_done"
cnt_body:
  %".19" = load i64, i64* %"cnt_i"
  %".20" = getelementptr {i32, i8*}*, {i32, i8*}** %".12", i64 %".19"
  %".21" = load {i32, i8*}*, {i32, i8*}** %".20"
  %".22" = call i1 @"pyobj_same_or_eq"({i32, i8*}* %".21", {i32, i8*}* %".2")
  br i1 %".22", label %"cnt_acc", label %"cnt_next"
cnt_done:
  %".32" = load i64, i64* %"count_acc"
  %".33" = call {i32, i8*}* @"create_int"(i64 %".32")
  ret {i32, i8*}* %".33"
cnt_acc:
  %".24" = load i64, i64* %"count_acc"
  %".25" = add i64 %".24", 1
  store i64 %".25", i64* %"count_acc"
  br label %"cnt_next"
cnt_next:
  %".28" = load i64, i64* %"cnt_i"
  %".29" = add i64 %".28", 1
  store i64 %".29", i64* %"cnt_i"
  br label %"cnt_cond"
}

@"str.count" = constant [6 x i8] c"count\00"
define {i32, i8*}* @"list_copy"({i32, i8*}* %".1")
{
entry:
  %".3" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".4" = load i8*, i8** %".3"
  %".5" = bitcast i8* %".4" to {i64, i64, {i32, i8*}**}*
  %".6" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".5", i32 0, i32 0
  %".7" = load i64, i64* %".6"
  %".8" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".5", i32 0, i32 2
  %".9" = load {i32, i8*}**, {i32, i8*}*** %".8"
  %".10" = call {i32, i8*}* @"create_list"()
  %".11" = getelementptr {i32, i8*}, {i32, i8*}* %".10", i32 0, i32 1
  %".12" = load i8*, i8** %".11"
  %".13" = bitcast i8* %".12" to {i64, i64, {i32, i8*}**}*
  %".14" = icmp eq i64 %".7", 0
  br i1 %".14", label %"cpy_after", label %"cpy_do"
cpy_do:
  %".16" = mul i64 %".7", 8
  %".17" = call i8* @"malloc"(i64 %".16")
  %".18" = bitcast {i32, i8*}** %".9" to i8*
  %".19" = mul i64 %".7", 8
  call void @"llvm.memcpy.p0i8.p0i8.i64"(i8* %".17", i8* %".18", i64 %".19", i1 0)
  %".21" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".13", i32 0, i32 0
  store i64 %".7", i64* %".21"
  %".23" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".13", i32 0, i32 1
  store i64 %".7", i64* %".23"
  %".25" = bitcast i8* %".17" to {i32, i8*}**
  %".26" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".13", i32 0, i32 2
  store {i32, i8*}** %".25", {i32, i8*}*** %".26"
  br label %"cpy_after"
cpy_after:
  ret {i32, i8*}* %".10"
}

define void @"list_clear"({i32, i8*}* %".1")
{
entry:
  %".3" = getelementptr [6 x i8], [6 x i8]* @"str.clear", i32 0, i32 0
  call void @"pyobj_require_tag"({i32, i8*}* %".1", i64 16, i8* %".3")
  %".5" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".6" = load i8*, i8** %".5"
  %".7" = bitcast i8* %".6" to {i64, i64, {i32, i8*}**}*
  %".8" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".7", i32 0, i32 0
  store i64 0, i64* %".8"
  ret void
}

@"str.clear" = constant [6 x i8] c"clear\00"
define {i32, i8*}* @"pyobj_iter_keys"({i32, i8*}* %".1")
{
entry:
  %".3" = getelementptr [39 x i8], [39 x i8]* @"str.TypeError_3a_20_27_25s_27_20object_20is_20not_20iterable", i32 0, i32 0
  %".4" = icmp ne {i32, i8*}* %".1", null
  br i1 %".4", label %"ik_have", label %"ik_null"
as_list:
  ret {i32, i8*}* %".1"
as_dict:
  %".18" = icmp eq i32 %".10", 5
  br i1 %".18", label %"dict_walk", label %"as_other"
as_other:
  %".50" = icmp eq i32 %".10", 2
  br i1 %".50", label %"as_str", label %"as_empty"
as_str:
  %".56" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".57" = load i8*, i8** %".56"
  %".58" = bitcast i8* %".57" to {i32, i8*}*
  %".59" = getelementptr {i32, i8*}, {i32, i8*}* %".58", i32 0, i32 0
  %".60" = load i32, i32* %".59"
  %".61" = getelementptr {i32, i8*}, {i32, i8*}* %".58", i32 0, i32 1
  %".62" = load i8*, i8** %".61"
  %".63" = sext i32 %".60" to i64
  %".64" = call {i32, i8*}* @"create_list"()
  %"ik_str_pos" = alloca i64
  store i64 0, i64* %"ik_str_pos"
  br label %"ik_str_cond"
as_empty:
  %".52" = getelementptr [39 x i8], [39 x i8]* @"str.TypeError_3a_20_27_25s_27_20object_20is_20not_20iterable", i32 0, i32 0
  %".53" = getelementptr [1 x i8], [1 x i8]* @"str.", i32 0, i32 0
  call void @"pyobj_panic_fmt"({i32, i8*}* %".1", i8* %".52", i8* %".53")
  unreachable
ik_null:
  %".6" = getelementptr [1 x i8], [1 x i8]* @"str.", i32 0, i32 0
  call void @"pyobj_panic_fmt"({i32, i8*}* %".1", i8* %".3", i8* %".6")
  unreachable
ik_have:
  %".9" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 0
  %".10" = load i32, i32* %".9"
  %".11" = icmp eq i32 %".10", 4
  %".12" = icmp eq i32 %".10", 8
  %".13" = or i1 %".11", %".12"
  %".14" = icmp eq i32 %".10", 9
  %".15" = or i1 %".13", %".14"
  br i1 %".15", label %"as_list", label %"as_dict"
dict_walk:
  %".20" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".21" = load i8*, i8** %".20"
  %".22" = bitcast i8* %".21" to {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}*
  %".23" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".22", i32 0, i32 0
  %".24" = load i64, i64* %".23"
  %".25" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".22", i32 0, i32 1
  %".26" = load i64, i64* %".25"
  %".27" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".22", i32 0, i32 2
  %".28" = load i64, i64* %".27"
  %".29" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".22", i32 0, i32 3
  %".30" = load i64*, i64** %".29"
  %".31" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".22", i32 0, i32 4
  %".32" = load [0 x {{i32, i8*}*, {i32, i8*}*}]*, [0 x {{i32, i8*}*, {i32, i8*}*}]** %".31"
  %".33" = call {i32, i8*}* @"create_list"()
  %"ik_pos" = alloca i64
  store i64 0, i64* %"ik_pos"
  br label %"ik_cond"
ik_cond:
  %".36" = load i64, i64* %"ik_pos"
  %".37" = icmp slt i64 %".36", %".26"
  br i1 %".37", label %"ik_body", label %"ik_done"
ik_body:
  %".39" = getelementptr [0 x {{i32, i8*}*, {i32, i8*}*}], [0 x {{i32, i8*}*, {i32, i8*}*}]* %".32", i32 0, i64 %".36"
  %".40" = getelementptr {{i32, i8*}*, {i32, i8*}*}, {{i32, i8*}*, {i32, i8*}*}* %".39", i32 0, i32 0
  %".41" = load {i32, i8*}*, {i32, i8*}** %".40"
  %".42" = icmp ne {i32, i8*}* %".41", null
  br i1 %".42", label %"ik_live", label %"ik_step"
ik_live:
  %".44" = call {i32, i8*}* @"list_append"({i32, i8*}* %".33", {i32, i8*}* %".41")
  br label %"ik_step"
ik_step:
  %".46" = add i64 %".36", 1
  store i64 %".46", i64* %"ik_pos"
  br label %"ik_cond"
ik_done:
  ret {i32, i8*}* %".33"
ik_str_cond:
  %".67" = load i64, i64* %"ik_str_pos"
  %".68" = icmp slt i64 %".67", %".63"
  br i1 %".68", label %"ik_str_body", label %"ik_str_done"
ik_str_body:
  %".70" = getelementptr i8, i8* %".62", i64 %".67"
  %".71" = load i8, i8* %".70"
  %".72" = and i8 %".71", 224
  %".73" = icmp eq i8 %".72", 192
  %".74" = and i8 %".71", 240
  %".75" = icmp eq i8 %".74", 224
  %".76" = and i8 %".71", 248
  %".77" = icmp eq i8 %".76", 240
  %".78" = select  i1 %".77", i64 4, i64 1
  %".79" = select  i1 %".75", i64 3, i64 %".78"
  %".80" = select  i1 %".73", i64 2, i64 %".79"
  %".81" = getelementptr i8, i8* %".62", i64 %".67"
  %".82" = trunc i64 %".80" to i32
  %".83" = call {i32, i8*}* @"create_str"(i8* %".81", i32 %".82")
  %".84" = call {i32, i8*}* @"list_append"({i32, i8*}* %".64", {i32, i8*}* %".83")
  %".85" = add i64 %".67", %".80"
  store i64 %".85", i64* %"ik_str_pos"
  br label %"ik_str_cond"
ik_str_done:
  ret {i32, i8*}* %".64"
}

@"str.TypeError_3a_20_27_25s_27_20object_20is_20not_20iterable" = constant [39 x i8] c"TypeError: '%s' object is not iterable\00"
define i64 @"pyobj_dict_count"({i32, i8*}* %".1")
{
entry:
  %".3" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 0
  %".4" = load i32, i32* %".3"
  %".5" = icmp eq i32 %".4", 5
  br i1 %".5", label %"as_dict", label %"not_dict"
as_dict:
  %".12" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".13" = load i8*, i8** %".12"
  %".14" = bitcast i8* %".13" to {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}*
  %".15" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".14", i32 0, i32 0
  %".16" = load i64, i64* %".15"
  %".17" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".14", i32 0, i32 1
  %".18" = load i64, i64* %".17"
  %".19" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".14", i32 0, i32 2
  %".20" = load i64, i64* %".19"
  %".21" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".14", i32 0, i32 3
  %".22" = load i64*, i64** %".21"
  %".23" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".14", i32 0, i32 4
  %".24" = load [0 x {{i32, i8*}*, {i32, i8*}*}]*, [0 x {{i32, i8*}*, {i32, i8*}*}]** %".23"
  ret i64 %".16"
as_set:
  %".10" = call i64 @"list_length"({i32, i8*}* %".1")
  ret i64 %".10"
not_dict:
  %".7" = icmp eq i32 %".4", 8
  br i1 %".7", label %"as_set", label %"as_other"
as_other:
  ret i64 -1
}

define i64 @"pyobj_dict_used"({i32, i8*}* %".1")
{
entry:
  %".3" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 0
  %".4" = load i32, i32* %".3"
  %".5" = icmp eq i32 %".4", 5
  br i1 %".5", label %"as_dict", label %"not_dict"
as_dict:
  %".11" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".12" = load i8*, i8** %".11"
  %".13" = bitcast i8* %".12" to {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}*
  %".14" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".13", i32 0, i32 0
  %".15" = load i64, i64* %".14"
  %".16" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".13", i32 0, i32 1
  %".17" = load i64, i64* %".16"
  %".18" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".13", i32 0, i32 2
  %".19" = load i64, i64* %".18"
  %".20" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".13", i32 0, i32 3
  %".21" = load i64*, i64** %".20"
  %".22" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".13", i32 0, i32 4
  %".23" = load [0 x {{i32, i8*}*, {i32, i8*}*}]*, [0 x {{i32, i8*}*, {i32, i8*}*}]** %".22"
  ret i64 %".17"
as_set:
  ret i64 -1
not_dict:
  %".7" = icmp eq i32 %".4", 8
  br i1 %".7", label %"as_set", label %"as_other"
as_other:
  ret i64 -1
}

define i64 @"pyobj_dict_entries_bits"({i32, i8*}* %".1")
{
entry:
  %".3" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 0
  %".4" = load i32, i32* %".3"
  %".5" = icmp eq i32 %".4", 5
  br i1 %".5", label %"as_dict", label %"not_dict"
as_dict:
  %".11" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".12" = load i8*, i8** %".11"
  %".13" = bitcast i8* %".12" to {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}*
  %".14" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".13", i32 0, i32 0
  %".15" = load i64, i64* %".14"
  %".16" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".13", i32 0, i32 1
  %".17" = load i64, i64* %".16"
  %".18" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".13", i32 0, i32 2
  %".19" = load i64, i64* %".18"
  %".20" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".13", i32 0, i32 3
  %".21" = load i64*, i64** %".20"
  %".22" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".13", i32 0, i32 4
  %".23" = load [0 x {{i32, i8*}*, {i32, i8*}*}]*, [0 x {{i32, i8*}*, {i32, i8*}*}]** %".22"
  %".24" = ptrtoint [0 x {{i32, i8*}*, {i32, i8*}*}]* %".23" to i64
  ret i64 %".24"
as_set:
  ret i64 0
not_dict:
  %".7" = icmp eq i32 %".4", 8
  br i1 %".7", label %"as_set", label %"as_other"
as_other:
  ret i64 0
}

define i64 @"pyobj_dict_watch"({i32, i8*}* %".1", i64 %".2", i64 %".3", i64 %".4")
{
entry:
  %".6" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 0
  %".7" = load i32, i32* %".6"
  %".8" = icmp eq i32 %".7", 5
  br i1 %".8", label %"as_dict", label %"not_dict"
as_dict:
  %".15" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".16" = load i8*, i8** %".15"
  %".17" = bitcast i8* %".16" to {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}*
  %".18" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".17", i32 0, i32 0
  %".19" = load i64, i64* %".18"
  %".20" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".17", i32 0, i32 1
  %".21" = load i64, i64* %".20"
  %".22" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".17", i32 0, i32 2
  %".23" = load i64, i64* %".22"
  %".24" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".17", i32 0, i32 3
  %".25" = load i64*, i64** %".24"
  %".26" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".17", i32 0, i32 4
  %".27" = load [0 x {{i32, i8*}*, {i32, i8*}*}]*, [0 x {{i32, i8*}*, {i32, i8*}*}]** %".26"
  %".28" = icmp ne i64 %".19", %".2"
  br i1 %".28", label %"size_moved", label %"shape_moved"
as_set:
  %".12" = call i64 @"list_length"({i32, i8*}* %".1")
  %".13" = icmp ne i64 %".12", %".2"
  br i1 %".13", label %"size_moved", label %"same_shape"
not_dict:
  %".10" = icmp eq i32 %".7", 8
  br i1 %".10", label %"as_set", label %"same_shape"
size_moved:
  ret i64 1
shape_moved:
  %".30" = icmp ne i64 %".21", %".3"
  %".31" = ptrtoint [0 x {{i32, i8*}*, {i32, i8*}*}]* %".27" to i64
  %".32" = icmp ne i64 %".31", %".4"
  %".33" = or i1 %".30", %".32"
  br i1 %".33", label %"churned", label %"same_shape"
same_shape:
  ret i64 0
churned:
  ret i64 2
}

define {i32, i8*}* @"pyobj_unpack_keys"({i32, i8*}* %".1")
{
entry:
  %".3" = icmp ne {i32, i8*}* %".1", null
  br i1 %".3", label %"uk_have", label %"uk_bad"
uk_have:
  %".5" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 0
  %".6" = load i32, i32* %".5"
  %".7" = icmp eq i32 %".6", 2
  %".8" = icmp eq i32 %".6", 4
  %".9" = or i1 %".7", %".8"
  %".10" = icmp eq i32 %".6", 5
  %".11" = or i1 %".9", %".10"
  %".12" = icmp eq i32 %".6", 8
  %".13" = or i1 %".11", %".12"
  %".14" = icmp eq i32 %".6", 9
  %".15" = or i1 %".13", %".14"
  br i1 %".15", label %"uk_ok", label %"uk_bad"
uk_ok:
  %".17" = call {i32, i8*}* @"pyobj_iter_keys"({i32, i8*}* %".1")
  ret {i32, i8*}* %".17"
uk_bad:
  %".19" = getelementptr [48 x i8], [48 x i8]* @"str.TypeError_3a_20cannot_20unpack_20non_2diterable_20_25s_20object", i32 0, i32 0
  %".20" = getelementptr [1 x i8], [1 x i8]* @"str.", i32 0, i32 0
  call void @"pyobj_panic_fmt"({i32, i8*}* %".1", i8* %".19", i8* %".20")
  unreachable
}

@"str.TypeError_3a_20cannot_20unpack_20non_2diterable_20_25s_20object" = constant [48 x i8] c"TypeError: cannot unpack non-iterable %s object\00"
define {i32, i8*}* @"list_sum"({i32, i8*}* %".1")
{
entry:
  %".3" = call {i32, i8*}* @"pyobj_iter_keys"({i32, i8*}* %".1")
  %".4" = getelementptr {i32, i8*}, {i32, i8*}* %".3", i32 0, i32 1
  %".5" = load i8*, i8** %".4"
  %".6" = bitcast i8* %".5" to {i64, i64, {i32, i8*}**}*
  %".7" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".6", i32 0, i32 0
  %".8" = load i64, i64* %".7"
  %".9" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".6", i32 0, i32 2
  %".10" = load {i32, i8*}**, {i32, i8*}*** %".9"
  %"sum_acc" = alloca {i32, i8*}*
  %".11" = call {i32, i8*}* @"create_int"(i64 0)
  store {i32, i8*}* %".11", {i32, i8*}** %"sum_acc"
  %"sum_i" = alloca i64
  store i64 0, i64* %"sum_i"
  br label %"sum_cond"
sum_cond:
  %".15" = load i64, i64* %"sum_i"
  %".16" = icmp slt i64 %".15", %".8"
  br i1 %".16", label %"sum_body", label %"sum_done"
sum_body:
  %".18" = load i64, i64* %"sum_i"
  %".19" = getelementptr {i32, i8*}*, {i32, i8*}** %".10", i64 %".18"
  %".20" = load {i32, i8*}*, {i32, i8*}** %".19"
  %".21" = load {i32, i8*}*, {i32, i8*}** %"sum_acc"
  %".22" = call {i32, i8*}* @"pyobj_add"({i32, i8*}* %".21", {i32, i8*}* %".20")
  store {i32, i8*}* %".22", {i32, i8*}** %"sum_acc"
  %".24" = load i64, i64* %"sum_i"
  %".25" = add i64 %".24", 1
  store i64 %".25", i64* %"sum_i"
  br label %"sum_cond"
sum_done:
  %".28" = load {i32, i8*}*, {i32, i8*}** %"sum_acc"
  ret {i32, i8*}* %".28"
}

define {i32, i8*}* @"str_upper"({i32, i8*}* %".1")
{
entry:
  %".3" = getelementptr [6 x i8], [6 x i8]* @"str.upper", i32 0, i32 0
  call void @"pyobj_require_tag"({i32, i8*}* %".1", i64 4, i8* %".3")
  %".5" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".6" = load i8*, i8** %".5"
  %".7" = bitcast i8* %".6" to {i32, i8*}*
  %".8" = getelementptr {i32, i8*}, {i32, i8*}* %".7", i32 0, i32 0
  %".9" = load i32, i32* %".8"
  %".10" = getelementptr {i32, i8*}, {i32, i8*}* %".7", i32 0, i32 1
  %".11" = load i8*, i8** %".10"
  %".12" = sext i32 %".9" to i64
  %".13" = add i64 %".12", 1
  %".14" = call i8* @"malloc"(i64 %".13")
  %".15" = sext i32 %".9" to i64
  %"fold_i" = alloca i64
  store i64 0, i64* %"fold_i"
  br label %"fold_cond"
fold_cond:
  %".18" = load i64, i64* %"fold_i"
  %".19" = icmp slt i64 %".18", %".15"
  br i1 %".19", label %"fold_body", label %"fold_done"
fold_body:
  %".21" = load i64, i64* %"fold_i"
  %".22" = getelementptr i8, i8* %".11", i64 %".21"
  %".23" = load i8, i8* %".22"
  %".24" = sext i8 %".23" to i32
  %".25" = icmp sge i32 %".24", 97
  %".26" = icmp sle i32 %".24", 122
  %".27" = and i1 %".25", %".26"
  %".28" = sub i8 %".23", 32
  %".29" = select  i1 %".27", i8 %".28", i8 %".23"
  %".30" = load i64, i64* %"fold_i"
  %".31" = getelementptr i8, i8* %".14", i64 %".30"
  store i8 %".29", i8* %".31"
  %".33" = load i64, i64* %"fold_i"
  %".34" = add i64 %".33", 1
  store i64 %".34", i64* %"fold_i"
  br label %"fold_cond"
fold_done:
  %".37" = sext i32 %".9" to i64
  %".38" = getelementptr i8, i8* %".14", i64 %".37"
  store i8 0, i8* %".38"
  %".40" = call {i32, i8*}* @"create_str"(i8* %".14", i32 %".9")
  ret {i32, i8*}* %".40"
}

@"str.upper" = constant [6 x i8] c"upper\00"
define {i32, i8*}* @"str_lower"({i32, i8*}* %".1")
{
entry:
  %".3" = getelementptr [6 x i8], [6 x i8]* @"str.lower", i32 0, i32 0
  call void @"pyobj_require_tag"({i32, i8*}* %".1", i64 4, i8* %".3")
  %".5" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".6" = load i8*, i8** %".5"
  %".7" = bitcast i8* %".6" to {i32, i8*}*
  %".8" = getelementptr {i32, i8*}, {i32, i8*}* %".7", i32 0, i32 0
  %".9" = load i32, i32* %".8"
  %".10" = getelementptr {i32, i8*}, {i32, i8*}* %".7", i32 0, i32 1
  %".11" = load i8*, i8** %".10"
  %".12" = sext i32 %".9" to i64
  %".13" = add i64 %".12", 1
  %".14" = call i8* @"malloc"(i64 %".13")
  %".15" = sext i32 %".9" to i64
  %"fold_i" = alloca i64
  store i64 0, i64* %"fold_i"
  br label %"fold_cond"
fold_cond:
  %".18" = load i64, i64* %"fold_i"
  %".19" = icmp slt i64 %".18", %".15"
  br i1 %".19", label %"fold_body", label %"fold_done"
fold_body:
  %".21" = load i64, i64* %"fold_i"
  %".22" = getelementptr i8, i8* %".11", i64 %".21"
  %".23" = load i8, i8* %".22"
  %".24" = sext i8 %".23" to i32
  %".25" = icmp sge i32 %".24", 65
  %".26" = icmp sle i32 %".24", 90
  %".27" = and i1 %".25", %".26"
  %".28" = add i8 %".23", 32
  %".29" = select  i1 %".27", i8 %".28", i8 %".23"
  %".30" = load i64, i64* %"fold_i"
  %".31" = getelementptr i8, i8* %".14", i64 %".30"
  store i8 %".29", i8* %".31"
  %".33" = load i64, i64* %"fold_i"
  %".34" = add i64 %".33", 1
  store i64 %".34", i64* %"fold_i"
  br label %"fold_cond"
fold_done:
  %".37" = sext i32 %".9" to i64
  %".38" = getelementptr i8, i8* %".14", i64 %".37"
  store i8 0, i8* %".38"
  %".40" = call {i32, i8*}* @"create_str"(i8* %".14", i32 %".9")
  ret {i32, i8*}* %".40"
}

@"str.lower" = constant [6 x i8] c"lower\00"
define {i32, i8*}* @"str_isdigit"({i32, i8*}* %".1")
{
entry:
  %".3" = getelementptr [8 x i8], [8 x i8]* @"str.isdigit", i32 0, i32 0
  call void @"pyobj_require_tag"({i32, i8*}* %".1", i64 4, i8* %".3")
  %".5" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".6" = load i8*, i8** %".5"
  %".7" = bitcast i8* %".6" to {i32, i8*}*
  %".8" = getelementptr {i32, i8*}, {i32, i8*}* %".7", i32 0, i32 0
  %".9" = load i32, i32* %".8"
  %".10" = sext i32 %".9" to i64
  %".11" = getelementptr {i32, i8*}, {i32, i8*}* %".7", i32 0, i32 1
  %".12" = load i8*, i8** %".11"
  %".13" = icmp eq i64 %".10", 0
  br i1 %".13", label %"pred_false", label %"pred_loop"
pred_ret:
  %".35" = call {i32, i8*}* @"create_bool"(i1 1)
  ret {i32, i8*}* %".35"
pred_false:
  %".29" = call {i32, i8*}* @"create_bool"(i1 0)
  ret {i32, i8*}* %".29"
pred_loop:
  %"pred_i" = alloca i64
  store i64 0, i64* %"pred_i"
  br label %"pred_cond"
pred_cond:
  %".17" = load i64, i64* %"pred_i"
  %".18" = icmp slt i64 %".17", %".10"
  br i1 %".18", label %"pred_body", label %"pred_ret"
pred_body:
  %".20" = load i64, i64* %"pred_i"
  %".21" = getelementptr i8, i8* %".12", i64 %".20"
  %".22" = load i8, i8* %".21"
  %".23" = icmp sge i8 %".22", 48
  %".24" = icmp sle i8 %".22", 57
  %".25" = and i1 %".23", %".24"
  %".26" = or i1 %".25", 0
  %".27" = or i1 0, %".26"
  br i1 %".27", label %"pred_step", label %"pred_false"
pred_step:
  %".31" = load i64, i64* %"pred_i"
  %".32" = add i64 %".31", 1
  store i64 %".32", i64* %"pred_i"
  br label %"pred_cond"
}

@"str.isdigit" = constant [8 x i8] c"isdigit\00"
define {i32, i8*}* @"str_isalpha"({i32, i8*}* %".1")
{
entry:
  %".3" = getelementptr [8 x i8], [8 x i8]* @"str.isalpha", i32 0, i32 0
  call void @"pyobj_require_tag"({i32, i8*}* %".1", i64 4, i8* %".3")
  %".5" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".6" = load i8*, i8** %".5"
  %".7" = bitcast i8* %".6" to {i32, i8*}*
  %".8" = getelementptr {i32, i8*}, {i32, i8*}* %".7", i32 0, i32 0
  %".9" = load i32, i32* %".8"
  %".10" = sext i32 %".9" to i64
  %".11" = getelementptr {i32, i8*}, {i32, i8*}* %".7", i32 0, i32 1
  %".12" = load i8*, i8** %".11"
  %".13" = icmp eq i64 %".10", 0
  br i1 %".13", label %"pred_false", label %"pred_loop"
pred_ret:
  %".40" = call {i32, i8*}* @"create_bool"(i1 1)
  ret {i32, i8*}* %".40"
pred_false:
  %".34" = call {i32, i8*}* @"create_bool"(i1 0)
  ret {i32, i8*}* %".34"
pred_loop:
  %"pred_i" = alloca i64
  store i64 0, i64* %"pred_i"
  br label %"pred_cond"
pred_cond:
  %".17" = load i64, i64* %"pred_i"
  %".18" = icmp slt i64 %".17", %".10"
  br i1 %".18", label %"pred_body", label %"pred_ret"
pred_body:
  %".20" = load i64, i64* %"pred_i"
  %".21" = getelementptr i8, i8* %".12", i64 %".20"
  %".22" = load i8, i8* %".21"
  %".23" = icmp sge i8 %".22", 65
  %".24" = icmp sle i8 %".22", 90
  %".25" = and i1 %".23", %".24"
  %".26" = or i1 %".25", 0
  %".27" = or i1 0, %".26"
  %".28" = icmp sge i8 %".22", 97
  %".29" = icmp sle i8 %".22", 122
  %".30" = and i1 %".28", %".29"
  %".31" = or i1 %".30", 0
  %".32" = or i1 %".27", %".31"
  br i1 %".32", label %"pred_step", label %"pred_false"
pred_step:
  %".36" = load i64, i64* %"pred_i"
  %".37" = add i64 %".36", 1
  store i64 %".37", i64* %"pred_i"
  br label %"pred_cond"
}

@"str.isalpha" = constant [8 x i8] c"isalpha\00"
define {i32, i8*}* @"str_isspace"({i32, i8*}* %".1")
{
entry:
  %".3" = getelementptr [8 x i8], [8 x i8]* @"str.isspace", i32 0, i32 0
  call void @"pyobj_require_tag"({i32, i8*}* %".1", i64 4, i8* %".3")
  %".5" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".6" = load i8*, i8** %".5"
  %".7" = bitcast i8* %".6" to {i32, i8*}*
  %".8" = getelementptr {i32, i8*}, {i32, i8*}* %".7", i32 0, i32 0
  %".9" = load i32, i32* %".8"
  %".10" = sext i32 %".9" to i64
  %".11" = getelementptr {i32, i8*}, {i32, i8*}* %".7", i32 0, i32 1
  %".12" = load i8*, i8** %".11"
  %".13" = icmp eq i64 %".10", 0
  br i1 %".13", label %"pred_false", label %"pred_loop"
pred_ret:
  %".42" = call {i32, i8*}* @"create_bool"(i1 1)
  ret {i32, i8*}* %".42"
pred_false:
  %".36" = call {i32, i8*}* @"create_bool"(i1 0)
  ret {i32, i8*}* %".36"
pred_loop:
  %"pred_i" = alloca i64
  store i64 0, i64* %"pred_i"
  br label %"pred_cond"
pred_cond:
  %".17" = load i64, i64* %"pred_i"
  %".18" = icmp slt i64 %".17", %".10"
  br i1 %".18", label %"pred_body", label %"pred_ret"
pred_body:
  %".20" = load i64, i64* %"pred_i"
  %".21" = getelementptr i8, i8* %".12", i64 %".20"
  %".22" = load i8, i8* %".21"
  %".23" = icmp eq i8 %".22", 32
  %".24" = or i1 0, %".23"
  %".25" = icmp eq i8 %".22", 9
  %".26" = or i1 %".24", %".25"
  %".27" = icmp eq i8 %".22", 10
  %".28" = or i1 %".26", %".27"
  %".29" = icmp eq i8 %".22", 11
  %".30" = or i1 %".28", %".29"
  %".31" = icmp eq i8 %".22", 12
  %".32" = or i1 %".30", %".31"
  %".33" = icmp eq i8 %".22", 13
  %".34" = or i1 %".32", %".33"
  br i1 %".34", label %"pred_step", label %"pred_false"
pred_step:
  %".38" = load i64, i64* %"pred_i"
  %".39" = add i64 %".38", 1
  store i64 %".39", i64* %"pred_i"
  br label %"pred_cond"
}

@"str.isspace" = constant [8 x i8] c"isspace\00"
define {i32, i8*}* @"str_find"({i32, i8*}* %".1", {i32, i8*}* %".2")
{
entry:
  %".4" = getelementptr [5 x i8], [5 x i8]* @"str.find", i32 0, i32 0
  call void @"pyobj_require_tag"({i32, i8*}* %".1", i64 4, i8* %".4")
  call void @"pyobj_str_arg"({i32, i8*}* %".2")
  %".7" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".8" = load i8*, i8** %".7"
  %".9" = bitcast i8* %".8" to {i32, i8*}*
  %".10" = getelementptr {i32, i8*}, {i32, i8*}* %".9", i32 0, i32 0
  %".11" = load i32, i32* %".10"
  %".12" = getelementptr {i32, i8*}, {i32, i8*}* %".9", i32 0, i32 1
  %".13" = load i8*, i8** %".12"
  %".14" = sext i32 %".11" to i64
  %".15" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 1
  %".16" = load i8*, i8** %".15"
  %".17" = bitcast i8* %".16" to {i32, i8*}*
  %".18" = getelementptr {i32, i8*}, {i32, i8*}* %".17", i32 0, i32 0
  %".19" = load i32, i32* %".18"
  %".20" = getelementptr {i32, i8*}, {i32, i8*}* %".17", i32 0, i32 1
  %".21" = load i8*, i8** %".20"
  %".22" = sext i32 %".19" to i64
  %".23" = icmp sgt i64 %".22", %".14"
  br i1 %".23", label %"search_miss", label %"search_scan"
search_miss:
  %".25" = call {i32, i8*}* @"create_int"(i64 -1)
  ret {i32, i8*}* %".25"
search_scan:
  %".27" = sub i64 %".14", %".22"
  %".28" = add i64 %".27", 1
  %"search_i" = alloca i64
  store i64 0, i64* %"search_i"
  br label %"search_cond"
search_cond:
  %".31" = load i64, i64* %"search_i"
  %".32" = icmp slt i64 %".31", %".28"
  br i1 %".32", label %"search_body", label %"search_after"
search_body:
  %".34" = load i64, i64* %"search_i"
  %".35" = getelementptr i8, i8* %".13", i64 %".34"
  %".36" = call i32 @"memcmp"(i8* %".35", i8* %".21", i64 %".22")
  %".37" = icmp eq i32 %".36", 0
  br i1 %".37", label %"search_hit", label %"search_step"
search_after:
  %".45" = call {i32, i8*}* @"create_int"(i64 -1)
  ret {i32, i8*}* %".45"
search_hit:
  %".39" = call i64 @"pyobj_utf8_cp_count"(i8* %".13", i64 %".34")
  %".40" = call {i32, i8*}* @"create_int"(i64 %".39")
  ret {i32, i8*}* %".40"
search_step:
  %".42" = add i64 %".34", 1
  store i64 %".42", i64* %"search_i"
  br label %"search_cond"
}

@"str.find" = constant [5 x i8] c"find\00"
define {i32, i8*}* @"str_rfind"({i32, i8*}* %".1", {i32, i8*}* %".2")
{
entry:
  %".4" = getelementptr [6 x i8], [6 x i8]* @"str.rfind", i32 0, i32 0
  call void @"pyobj_require_tag"({i32, i8*}* %".1", i64 4, i8* %".4")
  call void @"pyobj_str_arg"({i32, i8*}* %".2")
  %".7" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".8" = load i8*, i8** %".7"
  %".9" = bitcast i8* %".8" to {i32, i8*}*
  %".10" = getelementptr {i32, i8*}, {i32, i8*}* %".9", i32 0, i32 0
  %".11" = load i32, i32* %".10"
  %".12" = getelementptr {i32, i8*}, {i32, i8*}* %".9", i32 0, i32 1
  %".13" = load i8*, i8** %".12"
  %".14" = sext i32 %".11" to i64
  %".15" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 1
  %".16" = load i8*, i8** %".15"
  %".17" = bitcast i8* %".16" to {i32, i8*}*
  %".18" = getelementptr {i32, i8*}, {i32, i8*}* %".17", i32 0, i32 0
  %".19" = load i32, i32* %".18"
  %".20" = getelementptr {i32, i8*}, {i32, i8*}* %".17", i32 0, i32 1
  %".21" = load i8*, i8** %".20"
  %".22" = sext i32 %".19" to i64
  %".23" = icmp sgt i64 %".22", %".14"
  br i1 %".23", label %"search_miss", label %"search_scan"
search_miss:
  %".25" = call {i32, i8*}* @"create_int"(i64 -1)
  ret {i32, i8*}* %".25"
search_scan:
  %".27" = sub i64 %".14", %".22"
  %".28" = add i64 %".27", 1
  %".29" = sub i64 %".28", 1
  %"search_i" = alloca i64
  store i64 %".29", i64* %"search_i"
  br label %"search_cond"
search_cond:
  %".32" = load i64, i64* %"search_i"
  %".33" = icmp sge i64 %".32", 0
  br i1 %".33", label %"search_body", label %"search_after"
search_body:
  %".35" = load i64, i64* %"search_i"
  %".36" = getelementptr i8, i8* %".13", i64 %".35"
  %".37" = call i32 @"memcmp"(i8* %".36", i8* %".21", i64 %".22")
  %".38" = icmp eq i32 %".37", 0
  br i1 %".38", label %"search_hit", label %"search_step"
search_after:
  %".46" = call {i32, i8*}* @"create_int"(i64 -1)
  ret {i32, i8*}* %".46"
search_hit:
  %".40" = call i64 @"pyobj_utf8_cp_count"(i8* %".13", i64 %".35")
  %".41" = call {i32, i8*}* @"create_int"(i64 %".40")
  ret {i32, i8*}* %".41"
search_step:
  %".43" = sub i64 %".35", 1
  store i64 %".43", i64* %"search_i"
  br label %"search_cond"
}

@"str.rfind" = constant [6 x i8] c"rfind\00"
define {i32, i8*}* @"str_count"({i32, i8*}* %".1", {i32, i8*}* %".2")
{
entry:
  %".4" = getelementptr [6 x i8], [6 x i8]* @"str.count", i32 0, i32 0
  call void @"pyobj_require_tag"({i32, i8*}* %".1", i64 4, i8* %".4")
  call void @"pyobj_str_arg"({i32, i8*}* %".2")
  %".7" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".8" = load i8*, i8** %".7"
  %".9" = bitcast i8* %".8" to {i32, i8*}*
  %".10" = getelementptr {i32, i8*}, {i32, i8*}* %".9", i32 0, i32 0
  %".11" = load i32, i32* %".10"
  %".12" = getelementptr {i32, i8*}, {i32, i8*}* %".9", i32 0, i32 1
  %".13" = load i8*, i8** %".12"
  %".14" = sext i32 %".11" to i64
  %".15" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 1
  %".16" = load i8*, i8** %".15"
  %".17" = bitcast i8* %".16" to {i32, i8*}*
  %".18" = getelementptr {i32, i8*}, {i32, i8*}* %".17", i32 0, i32 0
  %".19" = load i32, i32* %".18"
  %".20" = getelementptr {i32, i8*}, {i32, i8*}* %".17", i32 0, i32 1
  %".21" = load i8*, i8** %".20"
  %".22" = sext i32 %".19" to i64
  %".23" = icmp eq i64 %".22", 0
  br i1 %".23", label %"sc_empty", label %"sc_init"
sc_empty:
  %".25" = call {i32, i8*}* @"pyobj_len"({i32, i8*}* %".1")
  %".26" = getelementptr {i32, i8*}, {i32, i8*}* %".25", i32 0, i32 1
  %".27" = load i8*, i8** %".26"
  %".28" = bitcast i8* %".27" to i64*
  %".29" = load i64, i64* %".28"
  %".30" = add i64 %".29", 1
  %".31" = call {i32, i8*}* @"create_int"(i64 %".30")
  ret {i32, i8*}* %".31"
sc_init:
  %"sc_count" = alloca i64
  %"sc_pos" = alloca i64
  store i64 0, i64* %"sc_count"
  store i64 0, i64* %"sc_pos"
  br label %"sc_cond"
sc_cond:
  %".36" = load i64, i64* %"sc_pos"
  %".37" = sub i64 %".14", %".22"
  %".38" = add i64 %".37", 1
  %".39" = icmp slt i64 %".36", %".38"
  br i1 %".39", label %"sc_body", label %"sc_end"
sc_body:
  %".41" = getelementptr i8, i8* %".13", i64 %".36"
  %".42" = call i32 @"memcmp"(i8* %".41", i8* %".21", i64 %".22")
  %".43" = icmp eq i32 %".42", 0
  br i1 %".43", label %"sc_hit", label %"sc_step"
sc_step:
  %".45" = load i64, i64* %"sc_pos"
  %".46" = add i64 %".45", 1
  store i64 %".46", i64* %"sc_pos"
  br label %"sc_cond"
sc_hit:
  %".49" = load i64, i64* %"sc_count"
  %".50" = add i64 %".49", 1
  store i64 %".50", i64* %"sc_count"
  %".52" = load i64, i64* %"sc_pos"
  %".53" = add i64 %".52", %".22"
  store i64 %".53", i64* %"sc_pos"
  br label %"sc_cond"
sc_end:
  %".56" = load i64, i64* %"sc_count"
  %".57" = call {i32, i8*}* @"create_int"(i64 %".56")
  ret {i32, i8*}* %".57"
}

define {i32, i8*}* @"pyobj_count_dispatch"({i32, i8*}* %".1", {i32, i8*}* %".2")
{
cd_entry:
  %".4" = getelementptr [6 x i8], [6 x i8]* @"str.count", i32 0, i32 0
  call void @"pyobj_require_tag"({i32, i8*}* %".1", i64 532, i8* %".4")
  %".6" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 0
  %".7" = load i32, i32* %".6"
  %".8" = icmp eq i32 %".7", 2
  br i1 %".8", label %"cd_str", label %"cd_list"
cd_str:
  %".10" = call {i32, i8*}* @"str_count"({i32, i8*}* %".1", {i32, i8*}* %".2")
  ret {i32, i8*}* %".10"
cd_list:
  %".12" = icmp eq i32 %".7", 4
  %".13" = icmp eq i32 %".7", 9
  %".14" = or i1 %".12", %".13"
  br i1 %".14", label %"cd_list_count", label %"cd_bad"
cd_list_count:
  %".16" = call {i32, i8*}* @"list_count"({i32, i8*}* %".1", {i32, i8*}* %".2")
  ret {i32, i8*}* %".16"
cd_bad:
  %".18" = getelementptr [51 x i8], [51 x i8]* @"str.TypeError_3a_20count_28_29_20is_20not_20supported_20on_20this_20object", i32 0, i32 0
  call void @"silu_panic"(i8* %".18")
  unreachable
}

@"str.TypeError_3a_20count_28_29_20is_20not_20supported_20on_20this_20object" = constant [51 x i8] c"TypeError: count() is not supported on this object\00"
define {i32, i8*}* @"list_index"({i32, i8*}* %".1", {i32, i8*}* %".2")
{
entry:
  %".4" = getelementptr [6 x i8], [6 x i8]* @"str.index", i32 0, i32 0
  call void @"pyobj_require_tag"({i32, i8*}* %".1", i64 528, i8* %".4")
  %".6" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".7" = load i8*, i8** %".6"
  %".8" = bitcast i8* %".7" to {i64, i64, {i32, i8*}**}*
  %".9" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".8", i32 0, i32 0
  %".10" = load i64, i64* %".9"
  %".11" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".8", i32 0, i32 2
  %".12" = load {i32, i8*}**, {i32, i8*}*** %".11"
  %"idx_found" = alloca i64
  store i64 -1, i64* %"idx_found"
  %"lidx_i" = alloca i64
  store i64 0, i64* %"lidx_i"
  br label %"lidx_cond"
lidx_cond:
  %".16" = load i64, i64* %"lidx_i"
  %".17" = icmp slt i64 %".16", %".10"
  br i1 %".17", label %"lidx_body", label %"lidx_done"
lidx_body:
  %".19" = load i64, i64* %"lidx_i"
  %".20" = getelementptr {i32, i8*}*, {i32, i8*}** %".12", i64 %".19"
  %".21" = load {i32, i8*}*, {i32, i8*}** %".20"
  %".22" = call i1 @"pyobj_same_or_eq"({i32, i8*}* %".21", {i32, i8*}* %".2")
  br i1 %".22", label %"lidx_hit", label %"lidx_next"
lidx_done:
  %".31" = load i64, i64* %"idx_found"
  %".32" = call {i32, i8*}* @"create_int"(i64 %".31")
  ret {i32, i8*}* %".32"
lidx_hit:
  %".24" = load i64, i64* %"lidx_i"
  store i64 %".24", i64* %"idx_found"
  br label %"lidx_done"
lidx_next:
  %".27" = load i64, i64* %"lidx_i"
  %".28" = add i64 %".27", 1
  store i64 %".28", i64* %"lidx_i"
  br label %"lidx_cond"
}

@"str.index" = constant [6 x i8] c"index\00"
define {i32, i8*}* @"pyobj_index_dispatch"({i32, i8*}* %".1", {i32, i8*}* %".2")
{
ix_entry:
  %".4" = icmp eq {i32, i8*}* %".1", null
  br i1 %".4", label %"bad", label %"ix_have"
ix_have:
  %".6" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 0
  %".7" = load i32, i32* %".6"
  %".8" = icmp eq i32 %".7", 2
  br i1 %".8", label %"ix_str", label %"ix_other"
bad:
  %".14" = getelementptr [6 x i8], [6 x i8]* @"str.index", i32 0, i32 0
  call void @"pyobj_require_tag"({i32, i8*}* %".1", i64 0, i8* %".14")
  unreachable
ix_str:
  %".17" = call {i32, i8*}* @"str_find"({i32, i8*}* %".1", {i32, i8*}* %".2")
  %".18" = getelementptr {i32, i8*}, {i32, i8*}* %".17", i32 0, i32 1
  %".19" = load i8*, i8** %".18"
  %".20" = bitcast i8* %".19" to i64*
  %".21" = load i64, i64* %".20"
  %".22" = icmp slt i64 %".21", 0
  br i1 %".22", label %"ix_miss", label %"ix_sret"
ix_other:
  %".10" = icmp eq i32 %".7", 4
  br i1 %".10", label %"ix_list", label %"ix_tuple_gate"
ix_list:
  %".28" = call {i32, i8*}* @"list_index"({i32, i8*}* %".1", {i32, i8*}* %".2")
  %".29" = getelementptr {i32, i8*}, {i32, i8*}* %".28", i32 0, i32 1
  %".30" = load i8*, i8** %".29"
  %".31" = bitcast i8* %".30" to i64*
  %".32" = load i64, i64* %".31"
  %".33" = icmp slt i64 %".32", 0
  br i1 %".33", label %"ix_lmiss", label %"ix_ret"
ix_tuple_gate:
  %".12" = icmp eq i32 %".7", 9
  br i1 %".12", label %"ix_tuple", label %"bad"
ix_tuple:
  %".39" = call {i32, i8*}* @"list_index"({i32, i8*}* %".1", {i32, i8*}* %".2")
  %".40" = getelementptr {i32, i8*}, {i32, i8*}* %".39", i32 0, i32 1
  %".41" = load i8*, i8** %".40"
  %".42" = bitcast i8* %".41" to i64*
  %".43" = load i64, i64* %".42"
  %".44" = icmp slt i64 %".43", 0
  br i1 %".44", label %"ix_tmiss", label %"ix_tret"
ix_miss:
  %".24" = getelementptr [32 x i8], [32 x i8]* @"str.ValueError_3a_20substring_20not_20found", i32 0, i32 0
  call void @"silu_panic"(i8* %".24")
  unreachable
ix_sret:
  ret {i32, i8*}* %".17"
ix_lmiss:
  %".35" = getelementptr [41 x i8], [41 x i8]* @"str.ValueError_3a_20list.index_28x_29_3a_20x_20not_20in_20list", i32 0, i32 0
  call void @"silu_panic"(i8* %".35")
  unreachable
ix_ret:
  ret {i32, i8*}* %".28"
ix_tmiss:
  %".46" = getelementptr [43 x i8], [43 x i8]* @"str.ValueError_3a_20tuple.index_28x_29_3a_20x_20not_20in_20tuple", i32 0, i32 0
  call void @"silu_panic"(i8* %".46")
  unreachable
ix_tret:
  ret {i32, i8*}* %".39"
}

@"str.ValueError_3a_20substring_20not_20found" = constant [32 x i8] c"ValueError: substring not found\00"
@"str.ValueError_3a_20list.index_28x_29_3a_20x_20not_20in_20list" = constant [41 x i8] c"ValueError: list.index(x): x not in list\00"
@"str.ValueError_3a_20tuple.index_28x_29_3a_20x_20not_20in_20tuple" = constant [43 x i8] c"ValueError: tuple.index(x): x not in tuple\00"
define i1 @"pyobj_set_subset"({i32, i8*}* %".1", {i32, i8*}* %".2")
{
ss_entry:
  %".4" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".5" = load i8*, i8** %".4"
  %".6" = bitcast i8* %".5" to {i64, i64, {i32, i8*}**}*
  %".7" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".6", i32 0, i32 0
  %".8" = load i64, i64* %".7"
  %".9" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".6", i32 0, i32 2
  %".10" = load {i32, i8*}**, {i32, i8*}*** %".9"
  %".11" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 1
  %".12" = load i8*, i8** %".11"
  %".13" = bitcast i8* %".12" to {i64, i64, {i32, i8*}**}*
  %".14" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".13", i32 0, i32 0
  %".15" = load i64, i64* %".14"
  %".16" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".13", i32 0, i32 2
  %".17" = load {i32, i8*}**, {i32, i8*}*** %".16"
  %"ss_i" = alloca i64
  %"ss_j" = alloca i64
  store i64 0, i64* %"ss_i"
  br label %"ss_cond"
ss_cond:
  %".20" = load i64, i64* %"ss_i"
  %".21" = icmp slt i64 %".20", %".8"
  br i1 %".21", label %"ss_body", label %"ss_done"
ss_body:
  %".23" = getelementptr {i32, i8*}*, {i32, i8*}** %".10", i64 %".20"
  %".24" = load {i32, i8*}*, {i32, i8*}** %".23"
  store i64 0, i64* %"ss_j"
  br label %"ss_ic"
ss_ic:
  %".27" = load i64, i64* %"ss_j"
  %".28" = icmp slt i64 %".27", %".15"
  br i1 %".28", label %"ss_ib", label %"ss_miss"
ss_ib:
  %".30" = getelementptr {i32, i8*}*, {i32, i8*}** %".17", i64 %".27"
  %".31" = load {i32, i8*}*, {i32, i8*}** %".30"
  %".32" = call i1 @"pyobj_same_or_eq"({i32, i8*}* %".24", {i32, i8*}* %".31")
  br i1 %".32", label %"ss_ostep", label %"ss_istep"
ss_istep:
  %".34" = add i64 %".27", 1
  store i64 %".34", i64* %"ss_j"
  br label %"ss_ic"
ss_ostep:
  %".37" = add i64 %".20", 1
  store i64 %".37", i64* %"ss_i"
  br label %"ss_cond"
ss_miss:
  ret i1 0
ss_done:
  ret i1 1
}

define i1 @"pyobj_str_eq_cstr"({i32, i8*}* %".1", i8* %".2", i64 %".3")
{
sec_entry:
  %".5" = icmp ne {i32, i8*}* %".1", null
  br i1 %".5", label %"sec_nn", label %"sec_out"
sec_nn:
  %".7" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 0
  %".8" = load i32, i32* %".7"
  %".9" = icmp eq i32 %".8", 2
  br i1 %".9", label %"sec_len_ok", label %"sec_out"
sec_len_ok:
  %".11" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".12" = load i8*, i8** %".11"
  %".13" = bitcast i8* %".12" to {i32, i8*}*
  %".14" = getelementptr {i32, i8*}, {i32, i8*}* %".13", i32 0, i32 0
  %".15" = load i32, i32* %".14"
  %".16" = getelementptr {i32, i8*}, {i32, i8*}* %".13", i32 0, i32 1
  %".17" = load i8*, i8** %".16"
  %".18" = sext i32 %".15" to i64
  %".19" = icmp eq i64 %".18", %".3"
  br i1 %".19", label %"sec_mem", label %"sec_out"
sec_mem:
  %".21" = call i32 @"memcmp"(i8* %".17", i8* %".2", i64 %".3")
  %".22" = icmp eq i32 %".21", 0
  br label %"sec_out"
sec_out:
  %".24" = phi  i1 [0, %"sec_entry"], [0, %"sec_nn"], [0, %"sec_len_ok"], [%".22", %"sec_mem"]
  ret i1 %".24"
}

define {i32, i8*}* @"pyobj_eq"({i32, i8*}* %".1", {i32, i8*}* %".2")
{
entry:
  %".4" = icmp eq {i32, i8*}* %".1", null
  %".5" = icmp eq {i32, i8*}* %".2", null
  %".6" = or i1 %".4", %".5"
  br i1 %".6", label %"null_check", label %"tags"
num_check:
  %".109" = icmp eq i32 %".12", 1
  %".110" = icmp eq i32 %".14", 1
  %".111" = or i1 %".109", %".110"
  br i1 %".111", label %"float_op", label %"int_op"
float_op:
  %".113" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".114" = load i8*, i8** %".113"
  %".115" = bitcast i8* %".114" to double*
  %".116" = load double, double* %".115"
  %".117" = bitcast i8* %".114" to i64*
  %".118" = load i64, i64* %".117"
  %".119" = sitofp i64 %".118" to double
  %".120" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 0
  %".121" = load i32, i32* %".120"
  %".122" = icmp eq i32 %".121", 1
  %".123" = select  i1 %".122", double %".116", double %".119"
  %".124" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 1
  %".125" = load i8*, i8** %".124"
  %".126" = bitcast i8* %".125" to double*
  %".127" = load double, double* %".126"
  %".128" = bitcast i8* %".125" to i64*
  %".129" = load i64, i64* %".128"
  %".130" = sitofp i64 %".129" to double
  %".131" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 0
  %".132" = load i32, i32* %".131"
  %".133" = icmp eq i32 %".132", 1
  %".134" = select  i1 %".133", double %".127", double %".130"
  %".135" = fcmp oeq double %".123", %".134"
  %".136" = call {i32, i8*}* @"create_bool"(i1 %".135")
  ret {i32, i8*}* %".136"
int_op:
  %".138" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".139" = load i8*, i8** %".138"
  %".140" = bitcast i8* %".139" to i64*
  %".141" = load i64, i64* %".140"
  %".142" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 1
  %".143" = load i8*, i8** %".142"
  %".144" = bitcast i8* %".143" to i64*
  %".145" = load i64, i64* %".144"
  %".146" = icmp eq i64 %".141", %".145"
  %".147" = call {i32, i8*}* @"create_bool"(i1 %".146")
  ret {i32, i8*}* %".147"
error:
  %".149" = call {i32, i8*}* @"create_bool"(i1 0)
  ret {i32, i8*}* %".149"
null_check:
  %".8" = and i1 %".4", %".5"
  %".9" = call {i32, i8*}* @"create_bool"(i1 %".8")
  ret {i32, i8*}* %".9"
tags:
  %".11" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 0
  %".12" = load i32, i32* %".11"
  %".13" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 0
  %".14" = load i32, i32* %".13"
  %".15" = icmp eq i32 %".12", 0
  %".16" = icmp eq i32 %".12", 1
  %".17" = icmp eq i32 %".12", 3
  %".18" = or i1 %".16", %".17"
  %".19" = or i1 %".15", %".18"
  %".20" = icmp eq i32 %".14", 0
  %".21" = icmp eq i32 %".14", 1
  %".22" = icmp eq i32 %".14", 3
  %".23" = or i1 %".21", %".22"
  %".24" = or i1 %".20", %".23"
  %".25" = and i1 %".19", %".24"
  br i1 %".25", label %"num_check", label %"str_check"
str_check:
  %".27" = icmp eq i32 %".12", 6
  %".28" = icmp eq i32 %".14", 6
  %".29" = and i1 %".27", %".28"
  br i1 %".29", label %"inst_check", label %"str_gate"
inst_check:
  %".31" = call i8* @"pyobj_instance_ptr"({i32, i8*}* %".1")
  %".32" = call i8* @"pyobj_instance_ptr"({i32, i8*}* %".2")
  %".33" = icmp eq i8* %".31", %".32"
  %".34" = call {i32, i8*}* @"create_bool"(i1 %".33")
  ret {i32, i8*}* %".34"
str_gate:
  %".36" = icmp eq i32 %".12", 2
  %".37" = icmp eq i32 %".14", 2
  %".38" = and i1 %".36", %".37"
  br i1 %".38", label %"str_op", label %"list_gate"
str_op:
  %".82" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".83" = load i8*, i8** %".82"
  %".84" = bitcast i8* %".83" to {i32, i8*}*
  %".85" = getelementptr {i32, i8*}, {i32, i8*}* %".84", i32 0, i32 0
  %".86" = load i32, i32* %".85"
  %".87" = getelementptr {i32, i8*}, {i32, i8*}* %".84", i32 0, i32 1
  %".88" = load i8*, i8** %".87"
  %".89" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 1
  %".90" = load i8*, i8** %".89"
  %".91" = bitcast i8* %".90" to {i32, i8*}*
  %".92" = getelementptr {i32, i8*}, {i32, i8*}* %".91", i32 0, i32 0
  %".93" = load i32, i32* %".92"
  %".94" = getelementptr {i32, i8*}, {i32, i8*}* %".91", i32 0, i32 1
  %".95" = load i8*, i8** %".94"
  %".96" = icmp slt i32 %".86", %".93"
  %".97" = select  i1 %".96", i32 %".86", i32 %".93"
  %".98" = sext i32 %".97" to i64
  %".99" = call i32 @"memcmp"(i8* %".88", i8* %".95", i64 %".98")
  %".100" = sext i32 %".99" to i64
  %".101" = icmp eq i64 %".100", 0
  %".102" = sext i32 %".86" to i64
  %".103" = sext i32 %".93" to i64
  %".104" = sub i64 %".102", %".103"
  %".105" = select  i1 %".101", i64 %".104", i64 %".100"
  %".106" = icmp eq i64 %".105", 0
  %".107" = call {i32, i8*}* @"create_bool"(i1 %".106")
  ret {i32, i8*}* %".107"
list_gate:
  %".40" = icmp eq i32 %".12", %".14"
  %".41" = icmp eq i32 %".12", 4
  %".42" = icmp eq i32 %".12", 9
  %".43" = or i1 %".41", %".42"
  %".44" = and i1 %".40", %".43"
  %".45" = icmp eq i32 %".12", 8
  %".46" = icmp eq i32 %".14", 8
  %".47" = and i1 %".45", %".46"
  br i1 %".44", label %"list_op", label %"mixed_list_tuple"
list_op:
  %".59" = call i1 @"pyobj_deep_eq"({i32, i8*}* %".1", {i32, i8*}* %".2")
  %".60" = call {i32, i8*}* @"create_bool"(i1 %".59")
  ret {i32, i8*}* %".60"
set_op:
  %".77" = call i1 @"pyobj_set_subset"({i32, i8*}* %".1", {i32, i8*}* %".2")
  %".78" = call i1 @"pyobj_set_subset"({i32, i8*}* %".2", {i32, i8*}* %".1")
  %".79" = and i1 %".77", %".78"
  %".80" = call {i32, i8*}* @"create_bool"(i1 %".79")
  ret {i32, i8*}* %".80"
seq_gate:
  %".62" = icmp eq i32 %".12", 5
  %".63" = icmp eq i32 %".14", 5
  %".64" = and i1 %".62", %".63"
  br i1 %".47", label %"set_op", label %"dict_gate"
dict_gate:
  %".66" = icmp eq i32 %".12", 7
  %".67" = icmp eq i32 %".14", 7
  %".68" = and i1 %".66", %".67"
  br i1 %".64", label %"dict_op", label %"fn_gate"
dict_op:
  %".74" = call i1 @"pyobj_dict_eq"({i32, i8*}* %".1", {i32, i8*}* %".2")
  %".75" = call {i32, i8*}* @"create_bool"(i1 %".74")
  ret {i32, i8*}* %".75"
mixed_list_tuple:
  %".49" = icmp eq i32 %".12", 4
  %".50" = icmp eq i32 %".12", 9
  %".51" = icmp eq i32 %".14", 4
  %".52" = icmp eq i32 %".14", 9
  %".53" = or i1 %".49", %".50"
  %".54" = or i1 %".51", %".52"
  %".55" = and i1 %".53", %".54"
  br i1 %".55", label %"mixed_lt_answer", label %"seq_gate"
mixed_lt_answer:
  %".57" = call {i32, i8*}* @"create_bool"(i1 0)
  ret {i32, i8*}* %".57"
fn_gate:
  br i1 %".68", label %"fn_op", label %"error"
fn_op:
  %".71" = call i1 @"pyobj_fn_eq"({i32, i8*}* %".1", {i32, i8*}* %".2")
  %".72" = call {i32, i8*}* @"create_bool"(i1 %".71")
  ret {i32, i8*}* %".72"
}

define {i32, i8*}* @"pyobj_ne"({i32, i8*}* %".1", {i32, i8*}* %".2")
{
entry:
  %".4" = icmp eq {i32, i8*}* %".1", null
  %".5" = icmp eq {i32, i8*}* %".2", null
  %".6" = or i1 %".4", %".5"
  br i1 %".6", label %"null_check", label %"tags"
num_check:
  %".115" = icmp eq i32 %".13", 1
  %".116" = icmp eq i32 %".15", 1
  %".117" = or i1 %".115", %".116"
  br i1 %".117", label %"float_op", label %"int_op"
float_op:
  %".119" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".120" = load i8*, i8** %".119"
  %".121" = bitcast i8* %".120" to double*
  %".122" = load double, double* %".121"
  %".123" = bitcast i8* %".120" to i64*
  %".124" = load i64, i64* %".123"
  %".125" = sitofp i64 %".124" to double
  %".126" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 0
  %".127" = load i32, i32* %".126"
  %".128" = icmp eq i32 %".127", 1
  %".129" = select  i1 %".128", double %".122", double %".125"
  %".130" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 1
  %".131" = load i8*, i8** %".130"
  %".132" = bitcast i8* %".131" to double*
  %".133" = load double, double* %".132"
  %".134" = bitcast i8* %".131" to i64*
  %".135" = load i64, i64* %".134"
  %".136" = sitofp i64 %".135" to double
  %".137" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 0
  %".138" = load i32, i32* %".137"
  %".139" = icmp eq i32 %".138", 1
  %".140" = select  i1 %".139", double %".133", double %".136"
  %".141" = fcmp une double %".129", %".140"
  %".142" = call {i32, i8*}* @"create_bool"(i1 %".141")
  ret {i32, i8*}* %".142"
int_op:
  %".144" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".145" = load i8*, i8** %".144"
  %".146" = bitcast i8* %".145" to i64*
  %".147" = load i64, i64* %".146"
  %".148" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 1
  %".149" = load i8*, i8** %".148"
  %".150" = bitcast i8* %".149" to i64*
  %".151" = load i64, i64* %".150"
  %".152" = icmp ne i64 %".147", %".151"
  %".153" = call {i32, i8*}* @"create_bool"(i1 %".152")
  ret {i32, i8*}* %".153"
error:
  %".155" = call {i32, i8*}* @"create_bool"(i1 1)
  ret {i32, i8*}* %".155"
null_check:
  %".8" = and i1 %".4", %".5"
  %".9" = xor i1 %".8", -1
  %".10" = call {i32, i8*}* @"create_bool"(i1 %".9")
  ret {i32, i8*}* %".10"
tags:
  %".12" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 0
  %".13" = load i32, i32* %".12"
  %".14" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 0
  %".15" = load i32, i32* %".14"
  %".16" = icmp eq i32 %".13", 0
  %".17" = icmp eq i32 %".13", 1
  %".18" = icmp eq i32 %".13", 3
  %".19" = or i1 %".17", %".18"
  %".20" = or i1 %".16", %".19"
  %".21" = icmp eq i32 %".15", 0
  %".22" = icmp eq i32 %".15", 1
  %".23" = icmp eq i32 %".15", 3
  %".24" = or i1 %".22", %".23"
  %".25" = or i1 %".21", %".24"
  %".26" = and i1 %".20", %".25"
  br i1 %".26", label %"num_check", label %"str_check"
str_check:
  %".28" = icmp eq i32 %".13", 6
  %".29" = icmp eq i32 %".15", 6
  %".30" = and i1 %".28", %".29"
  br i1 %".30", label %"inst_check", label %"str_gate"
inst_check:
  %".32" = call i8* @"pyobj_instance_ptr"({i32, i8*}* %".1")
  %".33" = call i8* @"pyobj_instance_ptr"({i32, i8*}* %".2")
  %".34" = icmp eq i8* %".32", %".33"
  %".35" = xor i1 %".34", -1
  %".36" = call {i32, i8*}* @"create_bool"(i1 %".35")
  ret {i32, i8*}* %".36"
str_gate:
  %".38" = icmp eq i32 %".13", 2
  %".39" = icmp eq i32 %".15", 2
  %".40" = and i1 %".38", %".39"
  br i1 %".40", label %"str_op", label %"list_gate"
str_op:
  %".88" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".89" = load i8*, i8** %".88"
  %".90" = bitcast i8* %".89" to {i32, i8*}*
  %".91" = getelementptr {i32, i8*}, {i32, i8*}* %".90", i32 0, i32 0
  %".92" = load i32, i32* %".91"
  %".93" = getelementptr {i32, i8*}, {i32, i8*}* %".90", i32 0, i32 1
  %".94" = load i8*, i8** %".93"
  %".95" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 1
  %".96" = load i8*, i8** %".95"
  %".97" = bitcast i8* %".96" to {i32, i8*}*
  %".98" = getelementptr {i32, i8*}, {i32, i8*}* %".97", i32 0, i32 0
  %".99" = load i32, i32* %".98"
  %".100" = getelementptr {i32, i8*}, {i32, i8*}* %".97", i32 0, i32 1
  %".101" = load i8*, i8** %".100"
  %".102" = icmp slt i32 %".92", %".99"
  %".103" = select  i1 %".102", i32 %".92", i32 %".99"
  %".104" = sext i32 %".103" to i64
  %".105" = call i32 @"memcmp"(i8* %".94", i8* %".101", i64 %".104")
  %".106" = sext i32 %".105" to i64
  %".107" = icmp eq i64 %".106", 0
  %".108" = sext i32 %".92" to i64
  %".109" = sext i32 %".99" to i64
  %".110" = sub i64 %".108", %".109"
  %".111" = select  i1 %".107", i64 %".110", i64 %".106"
  %".112" = icmp ne i64 %".111", 0
  %".113" = call {i32, i8*}* @"create_bool"(i1 %".112")
  ret {i32, i8*}* %".113"
list_gate:
  %".42" = icmp eq i32 %".13", %".15"
  %".43" = icmp eq i32 %".13", 4
  %".44" = icmp eq i32 %".13", 9
  %".45" = or i1 %".43", %".44"
  %".46" = and i1 %".42", %".45"
  %".47" = icmp eq i32 %".13", 8
  %".48" = icmp eq i32 %".15", 8
  %".49" = and i1 %".47", %".48"
  br i1 %".46", label %"list_op", label %"mixed_list_tuple"
list_op:
  %".61" = call i1 @"pyobj_deep_eq"({i32, i8*}* %".1", {i32, i8*}* %".2")
  %".62" = xor i1 %".61", -1
  %".63" = call {i32, i8*}* @"create_bool"(i1 %".62")
  ret {i32, i8*}* %".63"
set_op:
  %".82" = call i1 @"pyobj_set_subset"({i32, i8*}* %".1", {i32, i8*}* %".2")
  %".83" = call i1 @"pyobj_set_subset"({i32, i8*}* %".2", {i32, i8*}* %".1")
  %".84" = and i1 %".82", %".83"
  %".85" = xor i1 %".84", -1
  %".86" = call {i32, i8*}* @"create_bool"(i1 %".85")
  ret {i32, i8*}* %".86"
seq_gate:
  %".65" = icmp eq i32 %".13", 5
  %".66" = icmp eq i32 %".15", 5
  %".67" = and i1 %".65", %".66"
  br i1 %".49", label %"set_op", label %"dict_gate"
dict_gate:
  %".69" = icmp eq i32 %".13", 7
  %".70" = icmp eq i32 %".15", 7
  %".71" = and i1 %".69", %".70"
  br i1 %".67", label %"dict_op", label %"fn_gate"
dict_op:
  %".78" = call i1 @"pyobj_dict_eq"({i32, i8*}* %".1", {i32, i8*}* %".2")
  %".79" = xor i1 %".78", -1
  %".80" = call {i32, i8*}* @"create_bool"(i1 %".79")
  ret {i32, i8*}* %".80"
mixed_list_tuple:
  %".51" = icmp eq i32 %".13", 4
  %".52" = icmp eq i32 %".13", 9
  %".53" = icmp eq i32 %".15", 4
  %".54" = icmp eq i32 %".15", 9
  %".55" = or i1 %".51", %".52"
  %".56" = or i1 %".53", %".54"
  %".57" = and i1 %".55", %".56"
  br i1 %".57", label %"mixed_lt_answer", label %"seq_gate"
mixed_lt_answer:
  %".59" = call {i32, i8*}* @"create_bool"(i1 1)
  ret {i32, i8*}* %".59"
fn_gate:
  br i1 %".71", label %"fn_op", label %"error"
fn_op:
  %".74" = call i1 @"pyobj_fn_eq"({i32, i8*}* %".1", {i32, i8*}* %".2")
  %".75" = xor i1 %".74", -1
  %".76" = call {i32, i8*}* @"create_bool"(i1 %".75")
  ret {i32, i8*}* %".76"
}

define {i32, i8*}* @"pyobj_lt"({i32, i8*}* %".1", {i32, i8*}* %".2")
{
entry:
  %".4" = icmp eq {i32, i8*}* %".1", null
  %".5" = icmp eq {i32, i8*}* %".2", null
  %".6" = or i1 %".4", %".5"
  br i1 %".6", label %"null_check", label %"tags"
num_check:
  %".108" = icmp eq i32 %".14", 1
  %".109" = icmp eq i32 %".16", 1
  %".110" = or i1 %".108", %".109"
  br i1 %".110", label %"float_op", label %"int_op"
float_op:
  %".112" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".113" = load i8*, i8** %".112"
  %".114" = bitcast i8* %".113" to double*
  %".115" = load double, double* %".114"
  %".116" = bitcast i8* %".113" to i64*
  %".117" = load i64, i64* %".116"
  %".118" = sitofp i64 %".117" to double
  %".119" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 0
  %".120" = load i32, i32* %".119"
  %".121" = icmp eq i32 %".120", 1
  %".122" = select  i1 %".121", double %".115", double %".118"
  %".123" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 1
  %".124" = load i8*, i8** %".123"
  %".125" = bitcast i8* %".124" to double*
  %".126" = load double, double* %".125"
  %".127" = bitcast i8* %".124" to i64*
  %".128" = load i64, i64* %".127"
  %".129" = sitofp i64 %".128" to double
  %".130" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 0
  %".131" = load i32, i32* %".130"
  %".132" = icmp eq i32 %".131", 1
  %".133" = select  i1 %".132", double %".126", double %".129"
  %".134" = fcmp olt double %".122", %".133"
  %".135" = call {i32, i8*}* @"create_bool"(i1 %".134")
  ret {i32, i8*}* %".135"
int_op:
  %".137" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".138" = load i8*, i8** %".137"
  %".139" = bitcast i8* %".138" to i64*
  %".140" = load i64, i64* %".139"
  %".141" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 1
  %".142" = load i8*, i8** %".141"
  %".143" = bitcast i8* %".142" to i64*
  %".144" = load i64, i64* %".143"
  %".145" = icmp slt i64 %".140", %".144"
  %".146" = call {i32, i8*}* @"create_bool"(i1 %".145")
  ret {i32, i8*}* %".146"
error:
  %".148" = getelementptr [64 x i8], [64 x i8]* @"str.TypeError_3a_20_27_3c_27_20not_20supported_20between_20instances_20of_20_27_25s_27_20and_20_27_25s_27", i32 0, i32 0
  %".149" = call i8* @"pyobj_type_name"({i32, i8*}* %".2")
  call void @"pyobj_panic_fmt"({i32, i8*}* %".1", i8* %".148", i8* %".149")
  unreachable
null_check:
  %".8" = and i1 %".4", %".5"
  %".9" = getelementptr [64 x i8], [64 x i8]* @"str.TypeError_3a_20_27_3c_27_20not_20supported_20between_20instances_20of_20_27_25s_27_20and_20_27_25s_27", i32 0, i32 0
  %".10" = call i8* @"pyobj_type_name"({i32, i8*}* %".2")
  call void @"pyobj_panic_fmt"({i32, i8*}* %".1", i8* %".9", i8* %".10")
  unreachable
tags:
  %".13" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 0
  %".14" = load i32, i32* %".13"
  %".15" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 0
  %".16" = load i32, i32* %".15"
  %".17" = icmp eq i32 %".14", 0
  %".18" = icmp eq i32 %".14", 1
  %".19" = icmp eq i32 %".14", 3
  %".20" = or i1 %".18", %".19"
  %".21" = or i1 %".17", %".20"
  %".22" = icmp eq i32 %".16", 0
  %".23" = icmp eq i32 %".16", 1
  %".24" = icmp eq i32 %".16", 3
  %".25" = or i1 %".23", %".24"
  %".26" = or i1 %".22", %".25"
  %".27" = and i1 %".21", %".26"
  br i1 %".27", label %"num_check", label %"str_check"
str_check:
  %".29" = icmp eq i32 %".14", 6
  %".30" = icmp eq i32 %".16", 6
  %".31" = and i1 %".29", %".30"
  br i1 %".31", label %"inst_check", label %"str_gate"
inst_check:
  %".33" = call i8* @"pyobj_instance_ptr"({i32, i8*}* %".1")
  %".34" = call i8* @"pyobj_instance_ptr"({i32, i8*}* %".2")
  %".35" = icmp eq i8* %".33", %".34"
  br i1 %".35", label %"inst_op", label %"error"
str_gate:
  %".38" = icmp eq i32 %".14", 2
  %".39" = icmp eq i32 %".16", 2
  %".40" = and i1 %".38", %".39"
  br i1 %".40", label %"str_op", label %"list_gate"
inst_op:
  br label %"error"
str_op:
  %".81" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".82" = load i8*, i8** %".81"
  %".83" = bitcast i8* %".82" to {i32, i8*}*
  %".84" = getelementptr {i32, i8*}, {i32, i8*}* %".83", i32 0, i32 0
  %".85" = load i32, i32* %".84"
  %".86" = getelementptr {i32, i8*}, {i32, i8*}* %".83", i32 0, i32 1
  %".87" = load i8*, i8** %".86"
  %".88" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 1
  %".89" = load i8*, i8** %".88"
  %".90" = bitcast i8* %".89" to {i32, i8*}*
  %".91" = getelementptr {i32, i8*}, {i32, i8*}* %".90", i32 0, i32 0
  %".92" = load i32, i32* %".91"
  %".93" = getelementptr {i32, i8*}, {i32, i8*}* %".90", i32 0, i32 1
  %".94" = load i8*, i8** %".93"
  %".95" = icmp slt i32 %".85", %".92"
  %".96" = select  i1 %".95", i32 %".85", i32 %".92"
  %".97" = sext i32 %".96" to i64
  %".98" = call i32 @"memcmp"(i8* %".87", i8* %".94", i64 %".97")
  %".99" = sext i32 %".98" to i64
  %".100" = icmp eq i64 %".99", 0
  %".101" = sext i32 %".85" to i64
  %".102" = sext i32 %".92" to i64
  %".103" = sub i64 %".101", %".102"
  %".104" = select  i1 %".100", i64 %".103", i64 %".99"
  %".105" = icmp slt i64 %".104", 0
  %".106" = call {i32, i8*}* @"create_bool"(i1 %".105")
  ret {i32, i8*}* %".106"
list_gate:
  %".42" = icmp eq i32 %".14", %".16"
  %".43" = icmp eq i32 %".14", 4
  %".44" = icmp eq i32 %".14", 9
  %".45" = or i1 %".43", %".44"
  %".46" = and i1 %".42", %".45"
  %".47" = icmp eq i32 %".14", 8
  %".48" = icmp eq i32 %".16", 8
  %".49" = and i1 %".47", %".48"
  br i1 %".46", label %"list_op", label %"mixed_list_tuple"
list_op:
  %".60" = call i64 @"pyobj_list_cmp"({i32, i8*}* %".1", {i32, i8*}* %".2")
  %".61" = icmp slt i64 %".60", 0
  %".62" = call {i32, i8*}* @"create_bool"(i1 %".61")
  ret {i32, i8*}* %".62"
set_op:
  %".75" = call i1 @"pyobj_set_subset"({i32, i8*}* %".1", {i32, i8*}* %".2")
  %".76" = call i1 @"pyobj_set_subset"({i32, i8*}* %".2", {i32, i8*}* %".1")
  %".77" = xor i1 %".76", -1
  %".78" = and i1 %".75", %".77"
  %".79" = call {i32, i8*}* @"create_bool"(i1 %".78")
  ret {i32, i8*}* %".79"
seq_gate:
  %".64" = icmp eq i32 %".14", 5
  %".65" = icmp eq i32 %".16", 5
  %".66" = and i1 %".64", %".65"
  br i1 %".49", label %"set_op", label %"dict_gate"
dict_gate:
  %".68" = icmp eq i32 %".14", 7
  %".69" = icmp eq i32 %".16", 7
  %".70" = and i1 %".68", %".69"
  br i1 %".66", label %"dict_op", label %"fn_gate"
dict_op:
  br label %"error"
mixed_list_tuple:
  %".51" = icmp eq i32 %".14", 4
  %".52" = icmp eq i32 %".14", 9
  %".53" = icmp eq i32 %".16", 4
  %".54" = icmp eq i32 %".16", 9
  %".55" = or i1 %".51", %".52"
  %".56" = or i1 %".53", %".54"
  %".57" = and i1 %".55", %".56"
  br i1 %".57", label %"mixed_lt_answer", label %"seq_gate"
mixed_lt_answer:
  br label %"error"
fn_gate:
  br i1 %".70", label %"fn_op", label %"error"
fn_op:
  br label %"error"
}

@"str.TypeError_3a_20_27_3c_27_20not_20supported_20between_20instances_20of_20_27_25s_27_20and_20_27_25s_27" = constant [64 x i8] c"TypeError: '<' not supported between instances of '%s' and '%s'\00"
define {i32, i8*}* @"pyobj_le"({i32, i8*}* %".1", {i32, i8*}* %".2")
{
entry:
  %".4" = icmp eq {i32, i8*}* %".1", null
  %".5" = icmp eq {i32, i8*}* %".2", null
  %".6" = or i1 %".4", %".5"
  br i1 %".6", label %"null_check", label %"tags"
num_check:
  %".106" = icmp eq i32 %".14", 1
  %".107" = icmp eq i32 %".16", 1
  %".108" = or i1 %".106", %".107"
  br i1 %".108", label %"float_op", label %"int_op"
float_op:
  %".110" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".111" = load i8*, i8** %".110"
  %".112" = bitcast i8* %".111" to double*
  %".113" = load double, double* %".112"
  %".114" = bitcast i8* %".111" to i64*
  %".115" = load i64, i64* %".114"
  %".116" = sitofp i64 %".115" to double
  %".117" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 0
  %".118" = load i32, i32* %".117"
  %".119" = icmp eq i32 %".118", 1
  %".120" = select  i1 %".119", double %".113", double %".116"
  %".121" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 1
  %".122" = load i8*, i8** %".121"
  %".123" = bitcast i8* %".122" to double*
  %".124" = load double, double* %".123"
  %".125" = bitcast i8* %".122" to i64*
  %".126" = load i64, i64* %".125"
  %".127" = sitofp i64 %".126" to double
  %".128" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 0
  %".129" = load i32, i32* %".128"
  %".130" = icmp eq i32 %".129", 1
  %".131" = select  i1 %".130", double %".124", double %".127"
  %".132" = fcmp ole double %".120", %".131"
  %".133" = call {i32, i8*}* @"create_bool"(i1 %".132")
  ret {i32, i8*}* %".133"
int_op:
  %".135" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".136" = load i8*, i8** %".135"
  %".137" = bitcast i8* %".136" to i64*
  %".138" = load i64, i64* %".137"
  %".139" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 1
  %".140" = load i8*, i8** %".139"
  %".141" = bitcast i8* %".140" to i64*
  %".142" = load i64, i64* %".141"
  %".143" = icmp sle i64 %".138", %".142"
  %".144" = call {i32, i8*}* @"create_bool"(i1 %".143")
  ret {i32, i8*}* %".144"
error:
  %".146" = getelementptr [65 x i8], [65 x i8]* @"str.TypeError_3a_20_27_3c_3d_27_20not_20supported_20between_20instances_20of_20_27_25s_27_20and_20_27_25s_27", i32 0, i32 0
  %".147" = call i8* @"pyobj_type_name"({i32, i8*}* %".2")
  call void @"pyobj_panic_fmt"({i32, i8*}* %".1", i8* %".146", i8* %".147")
  unreachable
null_check:
  %".8" = and i1 %".4", %".5"
  %".9" = getelementptr [65 x i8], [65 x i8]* @"str.TypeError_3a_20_27_3c_3d_27_20not_20supported_20between_20instances_20of_20_27_25s_27_20and_20_27_25s_27", i32 0, i32 0
  %".10" = call i8* @"pyobj_type_name"({i32, i8*}* %".2")
  call void @"pyobj_panic_fmt"({i32, i8*}* %".1", i8* %".9", i8* %".10")
  unreachable
tags:
  %".13" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 0
  %".14" = load i32, i32* %".13"
  %".15" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 0
  %".16" = load i32, i32* %".15"
  %".17" = icmp eq i32 %".14", 0
  %".18" = icmp eq i32 %".14", 1
  %".19" = icmp eq i32 %".14", 3
  %".20" = or i1 %".18", %".19"
  %".21" = or i1 %".17", %".20"
  %".22" = icmp eq i32 %".16", 0
  %".23" = icmp eq i32 %".16", 1
  %".24" = icmp eq i32 %".16", 3
  %".25" = or i1 %".23", %".24"
  %".26" = or i1 %".22", %".25"
  %".27" = and i1 %".21", %".26"
  br i1 %".27", label %"num_check", label %"str_check"
str_check:
  %".29" = icmp eq i32 %".14", 6
  %".30" = icmp eq i32 %".16", 6
  %".31" = and i1 %".29", %".30"
  br i1 %".31", label %"inst_check", label %"str_gate"
inst_check:
  %".33" = call i8* @"pyobj_instance_ptr"({i32, i8*}* %".1")
  %".34" = call i8* @"pyobj_instance_ptr"({i32, i8*}* %".2")
  %".35" = icmp eq i8* %".33", %".34"
  br i1 %".35", label %"inst_op", label %"error"
str_gate:
  %".38" = icmp eq i32 %".14", 2
  %".39" = icmp eq i32 %".16", 2
  %".40" = and i1 %".38", %".39"
  br i1 %".40", label %"str_op", label %"list_gate"
inst_op:
  br label %"error"
str_op:
  %".79" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".80" = load i8*, i8** %".79"
  %".81" = bitcast i8* %".80" to {i32, i8*}*
  %".82" = getelementptr {i32, i8*}, {i32, i8*}* %".81", i32 0, i32 0
  %".83" = load i32, i32* %".82"
  %".84" = getelementptr {i32, i8*}, {i32, i8*}* %".81", i32 0, i32 1
  %".85" = load i8*, i8** %".84"
  %".86" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 1
  %".87" = load i8*, i8** %".86"
  %".88" = bitcast i8* %".87" to {i32, i8*}*
  %".89" = getelementptr {i32, i8*}, {i32, i8*}* %".88", i32 0, i32 0
  %".90" = load i32, i32* %".89"
  %".91" = getelementptr {i32, i8*}, {i32, i8*}* %".88", i32 0, i32 1
  %".92" = load i8*, i8** %".91"
  %".93" = icmp slt i32 %".83", %".90"
  %".94" = select  i1 %".93", i32 %".83", i32 %".90"
  %".95" = sext i32 %".94" to i64
  %".96" = call i32 @"memcmp"(i8* %".85", i8* %".92", i64 %".95")
  %".97" = sext i32 %".96" to i64
  %".98" = icmp eq i64 %".97", 0
  %".99" = sext i32 %".83" to i64
  %".100" = sext i32 %".90" to i64
  %".101" = sub i64 %".99", %".100"
  %".102" = select  i1 %".98", i64 %".101", i64 %".97"
  %".103" = icmp sle i64 %".102", 0
  %".104" = call {i32, i8*}* @"create_bool"(i1 %".103")
  ret {i32, i8*}* %".104"
list_gate:
  %".42" = icmp eq i32 %".14", %".16"
  %".43" = icmp eq i32 %".14", 4
  %".44" = icmp eq i32 %".14", 9
  %".45" = or i1 %".43", %".44"
  %".46" = and i1 %".42", %".45"
  %".47" = icmp eq i32 %".14", 8
  %".48" = icmp eq i32 %".16", 8
  %".49" = and i1 %".47", %".48"
  br i1 %".46", label %"list_op", label %"mixed_list_tuple"
list_op:
  %".60" = call i64 @"pyobj_list_cmp"({i32, i8*}* %".1", {i32, i8*}* %".2")
  %".61" = icmp sle i64 %".60", 0
  %".62" = call {i32, i8*}* @"create_bool"(i1 %".61")
  ret {i32, i8*}* %".62"
set_op:
  %".75" = call i1 @"pyobj_set_subset"({i32, i8*}* %".1", {i32, i8*}* %".2")
  %".76" = call i1 @"pyobj_set_subset"({i32, i8*}* %".2", {i32, i8*}* %".1")
  %".77" = call {i32, i8*}* @"create_bool"(i1 %".75")
  ret {i32, i8*}* %".77"
seq_gate:
  %".64" = icmp eq i32 %".14", 5
  %".65" = icmp eq i32 %".16", 5
  %".66" = and i1 %".64", %".65"
  br i1 %".49", label %"set_op", label %"dict_gate"
dict_gate:
  %".68" = icmp eq i32 %".14", 7
  %".69" = icmp eq i32 %".16", 7
  %".70" = and i1 %".68", %".69"
  br i1 %".66", label %"dict_op", label %"fn_gate"
dict_op:
  br label %"error"
mixed_list_tuple:
  %".51" = icmp eq i32 %".14", 4
  %".52" = icmp eq i32 %".14", 9
  %".53" = icmp eq i32 %".16", 4
  %".54" = icmp eq i32 %".16", 9
  %".55" = or i1 %".51", %".52"
  %".56" = or i1 %".53", %".54"
  %".57" = and i1 %".55", %".56"
  br i1 %".57", label %"mixed_lt_answer", label %"seq_gate"
mixed_lt_answer:
  br label %"error"
fn_gate:
  br i1 %".70", label %"fn_op", label %"error"
fn_op:
  br label %"error"
}

@"str.TypeError_3a_20_27_3c_3d_27_20not_20supported_20between_20instances_20of_20_27_25s_27_20and_20_27_25s_27" = constant [65 x i8] c"TypeError: '<=' not supported between instances of '%s' and '%s'\00"
define {i32, i8*}* @"pyobj_gt"({i32, i8*}* %".1", {i32, i8*}* %".2")
{
entry:
  %".4" = icmp eq {i32, i8*}* %".1", null
  %".5" = icmp eq {i32, i8*}* %".2", null
  %".6" = or i1 %".4", %".5"
  br i1 %".6", label %"null_check", label %"tags"
num_check:
  %".108" = icmp eq i32 %".14", 1
  %".109" = icmp eq i32 %".16", 1
  %".110" = or i1 %".108", %".109"
  br i1 %".110", label %"float_op", label %"int_op"
float_op:
  %".112" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".113" = load i8*, i8** %".112"
  %".114" = bitcast i8* %".113" to double*
  %".115" = load double, double* %".114"
  %".116" = bitcast i8* %".113" to i64*
  %".117" = load i64, i64* %".116"
  %".118" = sitofp i64 %".117" to double
  %".119" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 0
  %".120" = load i32, i32* %".119"
  %".121" = icmp eq i32 %".120", 1
  %".122" = select  i1 %".121", double %".115", double %".118"
  %".123" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 1
  %".124" = load i8*, i8** %".123"
  %".125" = bitcast i8* %".124" to double*
  %".126" = load double, double* %".125"
  %".127" = bitcast i8* %".124" to i64*
  %".128" = load i64, i64* %".127"
  %".129" = sitofp i64 %".128" to double
  %".130" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 0
  %".131" = load i32, i32* %".130"
  %".132" = icmp eq i32 %".131", 1
  %".133" = select  i1 %".132", double %".126", double %".129"
  %".134" = fcmp ogt double %".122", %".133"
  %".135" = call {i32, i8*}* @"create_bool"(i1 %".134")
  ret {i32, i8*}* %".135"
int_op:
  %".137" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".138" = load i8*, i8** %".137"
  %".139" = bitcast i8* %".138" to i64*
  %".140" = load i64, i64* %".139"
  %".141" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 1
  %".142" = load i8*, i8** %".141"
  %".143" = bitcast i8* %".142" to i64*
  %".144" = load i64, i64* %".143"
  %".145" = icmp sgt i64 %".140", %".144"
  %".146" = call {i32, i8*}* @"create_bool"(i1 %".145")
  ret {i32, i8*}* %".146"
error:
  %".148" = getelementptr [64 x i8], [64 x i8]* @"str.TypeError_3a_20_27_3e_27_20not_20supported_20between_20instances_20of_20_27_25s_27_20and_20_27_25s_27", i32 0, i32 0
  %".149" = call i8* @"pyobj_type_name"({i32, i8*}* %".2")
  call void @"pyobj_panic_fmt"({i32, i8*}* %".1", i8* %".148", i8* %".149")
  unreachable
null_check:
  %".8" = and i1 %".4", %".5"
  %".9" = getelementptr [64 x i8], [64 x i8]* @"str.TypeError_3a_20_27_3e_27_20not_20supported_20between_20instances_20of_20_27_25s_27_20and_20_27_25s_27", i32 0, i32 0
  %".10" = call i8* @"pyobj_type_name"({i32, i8*}* %".2")
  call void @"pyobj_panic_fmt"({i32, i8*}* %".1", i8* %".9", i8* %".10")
  unreachable
tags:
  %".13" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 0
  %".14" = load i32, i32* %".13"
  %".15" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 0
  %".16" = load i32, i32* %".15"
  %".17" = icmp eq i32 %".14", 0
  %".18" = icmp eq i32 %".14", 1
  %".19" = icmp eq i32 %".14", 3
  %".20" = or i1 %".18", %".19"
  %".21" = or i1 %".17", %".20"
  %".22" = icmp eq i32 %".16", 0
  %".23" = icmp eq i32 %".16", 1
  %".24" = icmp eq i32 %".16", 3
  %".25" = or i1 %".23", %".24"
  %".26" = or i1 %".22", %".25"
  %".27" = and i1 %".21", %".26"
  br i1 %".27", label %"num_check", label %"str_check"
str_check:
  %".29" = icmp eq i32 %".14", 6
  %".30" = icmp eq i32 %".16", 6
  %".31" = and i1 %".29", %".30"
  br i1 %".31", label %"inst_check", label %"str_gate"
inst_check:
  %".33" = call i8* @"pyobj_instance_ptr"({i32, i8*}* %".1")
  %".34" = call i8* @"pyobj_instance_ptr"({i32, i8*}* %".2")
  %".35" = icmp eq i8* %".33", %".34"
  br i1 %".35", label %"inst_op", label %"error"
str_gate:
  %".38" = icmp eq i32 %".14", 2
  %".39" = icmp eq i32 %".16", 2
  %".40" = and i1 %".38", %".39"
  br i1 %".40", label %"str_op", label %"list_gate"
inst_op:
  br label %"error"
str_op:
  %".81" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".82" = load i8*, i8** %".81"
  %".83" = bitcast i8* %".82" to {i32, i8*}*
  %".84" = getelementptr {i32, i8*}, {i32, i8*}* %".83", i32 0, i32 0
  %".85" = load i32, i32* %".84"
  %".86" = getelementptr {i32, i8*}, {i32, i8*}* %".83", i32 0, i32 1
  %".87" = load i8*, i8** %".86"
  %".88" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 1
  %".89" = load i8*, i8** %".88"
  %".90" = bitcast i8* %".89" to {i32, i8*}*
  %".91" = getelementptr {i32, i8*}, {i32, i8*}* %".90", i32 0, i32 0
  %".92" = load i32, i32* %".91"
  %".93" = getelementptr {i32, i8*}, {i32, i8*}* %".90", i32 0, i32 1
  %".94" = load i8*, i8** %".93"
  %".95" = icmp slt i32 %".85", %".92"
  %".96" = select  i1 %".95", i32 %".85", i32 %".92"
  %".97" = sext i32 %".96" to i64
  %".98" = call i32 @"memcmp"(i8* %".87", i8* %".94", i64 %".97")
  %".99" = sext i32 %".98" to i64
  %".100" = icmp eq i64 %".99", 0
  %".101" = sext i32 %".85" to i64
  %".102" = sext i32 %".92" to i64
  %".103" = sub i64 %".101", %".102"
  %".104" = select  i1 %".100", i64 %".103", i64 %".99"
  %".105" = icmp sgt i64 %".104", 0
  %".106" = call {i32, i8*}* @"create_bool"(i1 %".105")
  ret {i32, i8*}* %".106"
list_gate:
  %".42" = icmp eq i32 %".14", %".16"
  %".43" = icmp eq i32 %".14", 4
  %".44" = icmp eq i32 %".14", 9
  %".45" = or i1 %".43", %".44"
  %".46" = and i1 %".42", %".45"
  %".47" = icmp eq i32 %".14", 8
  %".48" = icmp eq i32 %".16", 8
  %".49" = and i1 %".47", %".48"
  br i1 %".46", label %"list_op", label %"mixed_list_tuple"
list_op:
  %".60" = call i64 @"pyobj_list_cmp"({i32, i8*}* %".1", {i32, i8*}* %".2")
  %".61" = icmp sgt i64 %".60", 0
  %".62" = call {i32, i8*}* @"create_bool"(i1 %".61")
  ret {i32, i8*}* %".62"
set_op:
  %".75" = call i1 @"pyobj_set_subset"({i32, i8*}* %".1", {i32, i8*}* %".2")
  %".76" = call i1 @"pyobj_set_subset"({i32, i8*}* %".2", {i32, i8*}* %".1")
  %".77" = xor i1 %".75", -1
  %".78" = and i1 %".76", %".77"
  %".79" = call {i32, i8*}* @"create_bool"(i1 %".78")
  ret {i32, i8*}* %".79"
seq_gate:
  %".64" = icmp eq i32 %".14", 5
  %".65" = icmp eq i32 %".16", 5
  %".66" = and i1 %".64", %".65"
  br i1 %".49", label %"set_op", label %"dict_gate"
dict_gate:
  %".68" = icmp eq i32 %".14", 7
  %".69" = icmp eq i32 %".16", 7
  %".70" = and i1 %".68", %".69"
  br i1 %".66", label %"dict_op", label %"fn_gate"
dict_op:
  br label %"error"
mixed_list_tuple:
  %".51" = icmp eq i32 %".14", 4
  %".52" = icmp eq i32 %".14", 9
  %".53" = icmp eq i32 %".16", 4
  %".54" = icmp eq i32 %".16", 9
  %".55" = or i1 %".51", %".52"
  %".56" = or i1 %".53", %".54"
  %".57" = and i1 %".55", %".56"
  br i1 %".57", label %"mixed_lt_answer", label %"seq_gate"
mixed_lt_answer:
  br label %"error"
fn_gate:
  br i1 %".70", label %"fn_op", label %"error"
fn_op:
  br label %"error"
}

@"str.TypeError_3a_20_27_3e_27_20not_20supported_20between_20instances_20of_20_27_25s_27_20and_20_27_25s_27" = constant [64 x i8] c"TypeError: '>' not supported between instances of '%s' and '%s'\00"
define {i32, i8*}* @"pyobj_ge"({i32, i8*}* %".1", {i32, i8*}* %".2")
{
entry:
  %".4" = icmp eq {i32, i8*}* %".1", null
  %".5" = icmp eq {i32, i8*}* %".2", null
  %".6" = or i1 %".4", %".5"
  br i1 %".6", label %"null_check", label %"tags"
num_check:
  %".106" = icmp eq i32 %".14", 1
  %".107" = icmp eq i32 %".16", 1
  %".108" = or i1 %".106", %".107"
  br i1 %".108", label %"float_op", label %"int_op"
float_op:
  %".110" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".111" = load i8*, i8** %".110"
  %".112" = bitcast i8* %".111" to double*
  %".113" = load double, double* %".112"
  %".114" = bitcast i8* %".111" to i64*
  %".115" = load i64, i64* %".114"
  %".116" = sitofp i64 %".115" to double
  %".117" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 0
  %".118" = load i32, i32* %".117"
  %".119" = icmp eq i32 %".118", 1
  %".120" = select  i1 %".119", double %".113", double %".116"
  %".121" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 1
  %".122" = load i8*, i8** %".121"
  %".123" = bitcast i8* %".122" to double*
  %".124" = load double, double* %".123"
  %".125" = bitcast i8* %".122" to i64*
  %".126" = load i64, i64* %".125"
  %".127" = sitofp i64 %".126" to double
  %".128" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 0
  %".129" = load i32, i32* %".128"
  %".130" = icmp eq i32 %".129", 1
  %".131" = select  i1 %".130", double %".124", double %".127"
  %".132" = fcmp oge double %".120", %".131"
  %".133" = call {i32, i8*}* @"create_bool"(i1 %".132")
  ret {i32, i8*}* %".133"
int_op:
  %".135" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".136" = load i8*, i8** %".135"
  %".137" = bitcast i8* %".136" to i64*
  %".138" = load i64, i64* %".137"
  %".139" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 1
  %".140" = load i8*, i8** %".139"
  %".141" = bitcast i8* %".140" to i64*
  %".142" = load i64, i64* %".141"
  %".143" = icmp sge i64 %".138", %".142"
  %".144" = call {i32, i8*}* @"create_bool"(i1 %".143")
  ret {i32, i8*}* %".144"
error:
  %".146" = getelementptr [65 x i8], [65 x i8]* @"str.TypeError_3a_20_27_3e_3d_27_20not_20supported_20between_20instances_20of_20_27_25s_27_20and_20_27_25s_27", i32 0, i32 0
  %".147" = call i8* @"pyobj_type_name"({i32, i8*}* %".2")
  call void @"pyobj_panic_fmt"({i32, i8*}* %".1", i8* %".146", i8* %".147")
  unreachable
null_check:
  %".8" = and i1 %".4", %".5"
  %".9" = getelementptr [65 x i8], [65 x i8]* @"str.TypeError_3a_20_27_3e_3d_27_20not_20supported_20between_20instances_20of_20_27_25s_27_20and_20_27_25s_27", i32 0, i32 0
  %".10" = call i8* @"pyobj_type_name"({i32, i8*}* %".2")
  call void @"pyobj_panic_fmt"({i32, i8*}* %".1", i8* %".9", i8* %".10")
  unreachable
tags:
  %".13" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 0
  %".14" = load i32, i32* %".13"
  %".15" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 0
  %".16" = load i32, i32* %".15"
  %".17" = icmp eq i32 %".14", 0
  %".18" = icmp eq i32 %".14", 1
  %".19" = icmp eq i32 %".14", 3
  %".20" = or i1 %".18", %".19"
  %".21" = or i1 %".17", %".20"
  %".22" = icmp eq i32 %".16", 0
  %".23" = icmp eq i32 %".16", 1
  %".24" = icmp eq i32 %".16", 3
  %".25" = or i1 %".23", %".24"
  %".26" = or i1 %".22", %".25"
  %".27" = and i1 %".21", %".26"
  br i1 %".27", label %"num_check", label %"str_check"
str_check:
  %".29" = icmp eq i32 %".14", 6
  %".30" = icmp eq i32 %".16", 6
  %".31" = and i1 %".29", %".30"
  br i1 %".31", label %"inst_check", label %"str_gate"
inst_check:
  %".33" = call i8* @"pyobj_instance_ptr"({i32, i8*}* %".1")
  %".34" = call i8* @"pyobj_instance_ptr"({i32, i8*}* %".2")
  %".35" = icmp eq i8* %".33", %".34"
  br i1 %".35", label %"inst_op", label %"error"
str_gate:
  %".38" = icmp eq i32 %".14", 2
  %".39" = icmp eq i32 %".16", 2
  %".40" = and i1 %".38", %".39"
  br i1 %".40", label %"str_op", label %"list_gate"
inst_op:
  br label %"error"
str_op:
  %".79" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".80" = load i8*, i8** %".79"
  %".81" = bitcast i8* %".80" to {i32, i8*}*
  %".82" = getelementptr {i32, i8*}, {i32, i8*}* %".81", i32 0, i32 0
  %".83" = load i32, i32* %".82"
  %".84" = getelementptr {i32, i8*}, {i32, i8*}* %".81", i32 0, i32 1
  %".85" = load i8*, i8** %".84"
  %".86" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 1
  %".87" = load i8*, i8** %".86"
  %".88" = bitcast i8* %".87" to {i32, i8*}*
  %".89" = getelementptr {i32, i8*}, {i32, i8*}* %".88", i32 0, i32 0
  %".90" = load i32, i32* %".89"
  %".91" = getelementptr {i32, i8*}, {i32, i8*}* %".88", i32 0, i32 1
  %".92" = load i8*, i8** %".91"
  %".93" = icmp slt i32 %".83", %".90"
  %".94" = select  i1 %".93", i32 %".83", i32 %".90"
  %".95" = sext i32 %".94" to i64
  %".96" = call i32 @"memcmp"(i8* %".85", i8* %".92", i64 %".95")
  %".97" = sext i32 %".96" to i64
  %".98" = icmp eq i64 %".97", 0
  %".99" = sext i32 %".83" to i64
  %".100" = sext i32 %".90" to i64
  %".101" = sub i64 %".99", %".100"
  %".102" = select  i1 %".98", i64 %".101", i64 %".97"
  %".103" = icmp sge i64 %".102", 0
  %".104" = call {i32, i8*}* @"create_bool"(i1 %".103")
  ret {i32, i8*}* %".104"
list_gate:
  %".42" = icmp eq i32 %".14", %".16"
  %".43" = icmp eq i32 %".14", 4
  %".44" = icmp eq i32 %".14", 9
  %".45" = or i1 %".43", %".44"
  %".46" = and i1 %".42", %".45"
  %".47" = icmp eq i32 %".14", 8
  %".48" = icmp eq i32 %".16", 8
  %".49" = and i1 %".47", %".48"
  br i1 %".46", label %"list_op", label %"mixed_list_tuple"
list_op:
  %".60" = call i64 @"pyobj_list_cmp"({i32, i8*}* %".1", {i32, i8*}* %".2")
  %".61" = icmp sge i64 %".60", 0
  %".62" = call {i32, i8*}* @"create_bool"(i1 %".61")
  ret {i32, i8*}* %".62"
set_op:
  %".75" = call i1 @"pyobj_set_subset"({i32, i8*}* %".1", {i32, i8*}* %".2")
  %".76" = call i1 @"pyobj_set_subset"({i32, i8*}* %".2", {i32, i8*}* %".1")
  %".77" = call {i32, i8*}* @"create_bool"(i1 %".76")
  ret {i32, i8*}* %".77"
seq_gate:
  %".64" = icmp eq i32 %".14", 5
  %".65" = icmp eq i32 %".16", 5
  %".66" = and i1 %".64", %".65"
  br i1 %".49", label %"set_op", label %"dict_gate"
dict_gate:
  %".68" = icmp eq i32 %".14", 7
  %".69" = icmp eq i32 %".16", 7
  %".70" = and i1 %".68", %".69"
  br i1 %".66", label %"dict_op", label %"fn_gate"
dict_op:
  br label %"error"
mixed_list_tuple:
  %".51" = icmp eq i32 %".14", 4
  %".52" = icmp eq i32 %".14", 9
  %".53" = icmp eq i32 %".16", 4
  %".54" = icmp eq i32 %".16", 9
  %".55" = or i1 %".51", %".52"
  %".56" = or i1 %".53", %".54"
  %".57" = and i1 %".55", %".56"
  br i1 %".57", label %"mixed_lt_answer", label %"seq_gate"
mixed_lt_answer:
  br label %"error"
fn_gate:
  br i1 %".70", label %"fn_op", label %"error"
fn_op:
  br label %"error"
}

@"str.TypeError_3a_20_27_3e_3d_27_20not_20supported_20between_20instances_20of_20_27_25s_27_20and_20_27_25s_27" = constant [65 x i8] c"TypeError: '>=' not supported between instances of '%s' and '%s'\00"
define {i32, i8*}* @"create_tuple"()
{
entry:
  %".2" = call i8* @"malloc"(i64 16)
  %".3" = bitcast i8* %".2" to {i32, i8*}*
  %".4" = getelementptr {i32, i8*}, {i32, i8*}* %".3", i32 0, i32 0
  store i32 9, i32* %".4"
  %".6" = call i8* @"malloc"(i64 24)
  %".7" = bitcast i8* %".6" to {i64, i64, {i32, i8*}**}*
  %".8" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".7", i32 0, i32 0
  store i64 0, i64* %".8"
  %".10" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".7", i32 0, i32 1
  store i64 0, i64* %".10"
  %".12" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".7", i32 0, i32 2
  store {i32, i8*}** null, {i32, i8*}*** %".12"
  %".14" = getelementptr {i32, i8*}, {i32, i8*}* %".3", i32 0, i32 1
  store i8* %".6", i8** %".14"
  ret {i32, i8*}* %".3"
}

define i64 @"pyobj_hash"({i32, i8*}* %".1")
{
entry:
  %".3" = icmp eq {i32, i8*}* %".1", null
  br i1 %".3", label %"hash_zero", label %"dispatch"
dispatch:
  %".5" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 0
  %".6" = load i32, i32* %".5"
  switch i32 %".6", label %"hash_int" [i32 1, label %"hash_float" i32 2, label %"hash_str" i32 5, label %"hash_zero" i32 6, label %"hash_inst"]
hash_int:
  %".11" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".12" = load i8*, i8** %".11"
  %".13" = bitcast i8* %".12" to i64*
  %".14" = load i64, i64* %".13"
  ret i64 %".14"
hash_float:
  %".16" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".17" = load i8*, i8** %".16"
  %".18" = bitcast i8* %".17" to i64*
  %".19" = load i64, i64* %".18"
  %".20" = call i1 @"pyobj_float_is_int"(i64 %".19")
  br i1 %".20", label %"hash_float_int", label %"hash_float_bits"
hash_str:
  %".27" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".28" = load i8*, i8** %".27"
  %".29" = bitcast i8* %".28" to {i32, i8*}*
  %".30" = getelementptr {i32, i8*}, {i32, i8*}* %".29", i32 0, i32 0
  %".31" = load i32, i32* %".30"
  %".32" = getelementptr {i32, i8*}, {i32, i8*}* %".29", i32 0, i32 1
  %".33" = load i8*, i8** %".32"
  %"fnv_h" = alloca i64
  %"fnv_i" = alloca i64
  store i64 -3750763034362895579, i64* %"fnv_h"
  store i64 0, i64* %"fnv_i"
  br label %"fnv_cond"
hash_zero:
  ret i64 0
hash_inst:
  %".8" = call i8* @"pyobj_instance_ptr"({i32, i8*}* %".1")
  %".9" = ptrtoint i8* %".8" to i64
  ret i64 %".9"
hash_float_int:
  %".22" = bitcast i8* %".17" to double*
  %".23" = load double, double* %".22"
  %".24" = fptosi double %".23" to i64
  ret i64 %".24"
hash_float_bits:
  ret i64 %".19"
fnv_cond:
  %".37" = load i64, i64* %"fnv_i"
  %".38" = sext i32 %".31" to i64
  %".39" = icmp slt i64 %".37", %".38"
  br i1 %".39", label %"fnv_body", label %"fnv_done"
fnv_body:
  %".41" = getelementptr i8, i8* %".33", i64 %".37"
  %".42" = load i8, i8* %".41"
  %".43" = load i64, i64* %"fnv_h"
  %".44" = zext i8 %".42" to i64
  %".45" = xor i64 %".43", %".44"
  %".46" = mul i64 %".45", 1099511628211
  store i64 %".46", i64* %"fnv_h"
  %".48" = add i64 %".37", 1
  store i64 %".48", i64* %"fnv_i"
  br label %"fnv_cond"
fnv_done:
  %".51" = load i64, i64* %"fnv_h"
  ret i64 %".51"
}

define void @"pyobj_hash_key"({i32, i8*}* %".1")
{
hk_entry:
  %".3" = icmp ne {i32, i8*}* %".1", null
  br i1 %".3", label %"hk_have", label %"hk_ok"
hk_have:
  %".5" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 0
  %".6" = load i32, i32* %".5"
  %".7" = icmp eq i32 %".6", 4
  %".8" = icmp eq i32 %".6", 5
  %".9" = or i1 %".7", %".8"
  %".10" = icmp eq i32 %".6", 8
  %".11" = or i1 %".9", %".10"
  br i1 %".11", label %"hk_bad", label %"hk_tuple_chk"
hk_tuple_chk:
  %".13" = icmp eq i32 %".6", 9
  br i1 %".13", label %"hk_tuple", label %"hk_ok"
hk_tuple:
  %".15" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".16" = load i8*, i8** %".15"
  %".17" = bitcast i8* %".16" to {i64, i64, {i32, i8*}**}*
  %".18" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".17", i32 0, i32 0
  %".19" = load i64, i64* %".18"
  %".20" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".17", i32 0, i32 2
  %".21" = load {i32, i8*}**, {i32, i8*}*** %".20"
  %"hk_i" = alloca i64
  store i64 0, i64* %"hk_i"
  br label %"hk_cond"
hk_cond:
  %".24" = load i64, i64* %"hk_i"
  %".25" = icmp slt i64 %".24", %".19"
  br i1 %".25", label %"hk_body", label %"hk_ok"
hk_body:
  %".27" = getelementptr {i32, i8*}*, {i32, i8*}** %".21", i64 %".24"
  %".28" = load {i32, i8*}*, {i32, i8*}** %".27"
  call void @"pyobj_hash_key"({i32, i8*}* %".28")
  %".30" = add i64 %".24", 1
  store i64 %".30", i64* %"hk_i"
  br label %"hk_cond"
hk_bad:
  %".33" = getelementptr [33 x i8], [33 x i8]* @"str.TypeError_3a_20unhashable_20type_3a_20_27_25s_27", i32 0, i32 0
  %".34" = getelementptr [1 x i8], [1 x i8]* @"str.", i32 0, i32 0
  call void @"pyobj_panic_fmt"({i32, i8*}* %".1", i8* %".33", i8* %".34")
  unreachable
hk_ok:
  ret void
}

@"str.TypeError_3a_20unhashable_20type_3a_20_27_25s_27" = constant [33 x i8] c"TypeError: unhashable type: '%s'\00"
define i64 @"dict_find_probe"({i32, i8*}* %".1", {i32, i8*}* %".2", i64* %".3")
{
entry:
  call void @"pyobj_hash_key"({i32, i8*}* %".2")
  %".6" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".7" = load i8*, i8** %".6"
  %".8" = bitcast i8* %".7" to {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}*
  %".9" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".8", i32 0, i32 0
  %".10" = load i64, i64* %".9"
  %".11" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".8", i32 0, i32 1
  %".12" = load i64, i64* %".11"
  %".13" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".8", i32 0, i32 2
  %".14" = load i64, i64* %".13"
  %".15" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".8", i32 0, i32 3
  %".16" = load i64*, i64** %".15"
  %".17" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".8", i32 0, i32 4
  %".18" = load [0 x {{i32, i8*}*, {i32, i8*}*}]*, [0 x {{i32, i8*}*, {i32, i8*}*}]** %".17"
  %".19" = call i64 @"pyobj_hash"({i32, i8*}* %".2")
  %"probe_slot" = alloca i64
  %"probe_tomb.1" = alloca i64
  %".20" = and i64 %".19", %".14"
  store i64 %".20", i64* %"probe_slot"
  store i64 -1, i64* %"probe_tomb.1"
  br label %"probe_cond"
probe_cond:
  %".24" = load i64, i64* %"probe_slot"
  %".25" = getelementptr i64, i64* %".16", i64 %".24"
  %".26" = load i64, i64* %".25"
  %".27" = icmp eq i64 %".26", 0
  %".28" = icmp eq i64 %".26", -1
  br i1 %".27", label %"probe_empty", label %"probe_body"
probe_body:
  br i1 %".28", label %"probe_tomb", label %"probe_hit"
probe_hit:
  %".41" = sub i64 %".26", 1
  %".42" = getelementptr [0 x {{i32, i8*}*, {i32, i8*}*}], [0 x {{i32, i8*}*, {i32, i8*}*}]* %".18", i32 0, i64 %".41"
  %".43" = getelementptr {{i32, i8*}*, {i32, i8*}*}, {{i32, i8*}*, {i32, i8*}*}* %".42", i32 0, i32 0
  %".44" = load {i32, i8*}*, {i32, i8*}** %".43"
  %".45" = call i1 @"pyobj_same_or_eq"({i32, i8*}* %".44", {i32, i8*}* %".2")
  br i1 %".45", label %"probe_match", label %"probe_step"
probe_empty:
  %".30" = load i64, i64* %"probe_tomb.1"
  %".31" = icmp sge i64 %".30", 0
  %".32" = select  i1 %".31", i64 %".30", i64 %".24"
  store i64 %".32", i64* %".3"
  ret i64 -1
probe_tomb:
  %".36" = load i64, i64* %"probe_tomb.1"
  %".37" = icmp slt i64 %".36", 0
  %".38" = select  i1 %".37", i64 %".24", i64 %".36"
  store i64 %".38", i64* %"probe_tomb.1"
  br label %"probe_step"
probe_step:
  %".50" = load i64, i64* %"probe_slot"
  %".51" = add i64 %".50", 1
  %".52" = and i64 %".51", %".14"
  store i64 %".52", i64* %"probe_slot"
  br label %"probe_cond"
probe_match:
  store i64 %".24", i64* %".3"
  %".48" = sub i64 %".26", 1
  ret i64 %".48"
}

define void @"dict_rehash"({i32, i8*}* %".1")
{
entry:
  %".3" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".4" = load i8*, i8** %".3"
  %".5" = bitcast i8* %".4" to {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}*
  %".6" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".5", i32 0, i32 0
  %".7" = load i64, i64* %".6"
  %".8" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".5", i32 0, i32 1
  %".9" = load i64, i64* %".8"
  %".10" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".5", i32 0, i32 2
  %".11" = load i64, i64* %".10"
  %".12" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".5", i32 0, i32 3
  %".13" = load i64*, i64** %".12"
  %".14" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".5", i32 0, i32 4
  %".15" = load [0 x {{i32, i8*}*, {i32, i8*}*}]*, [0 x {{i32, i8*}*, {i32, i8*}*}]** %".14"
  %".16" = add i64 %".11", 1
  %".17" = icmp eq i64 %".16", 0
  %".18" = mul i64 %".16", 2
  %".19" = select  i1 %".17", i64 4, i64 %".18"
  %".20" = sub i64 %".19", 1
  %".21" = call i8* @"calloc"(i64 %".19", i64 8)
  %".22" = bitcast i8* %".21" to i64*
  %".23" = mul i64 %".19", 16
  %".24" = call i8* @"malloc"(i64 %".23")
  %".25" = bitcast i8* %".24" to [0 x {{i32, i8*}*, {i32, i8*}*}]*
  %"reh_j" = alloca i64
  %"reh_i" = alloca i64
  %"reh_s" = alloca i64
  store i64 0, i64* %"reh_j"
  store i64 0, i64* %"reh_i"
  br label %"reh_scan_cond"
reh_scan_cond:
  %".29" = load i64, i64* %"reh_i"
  %".30" = icmp slt i64 %".29", %".9"
  br i1 %".30", label %"reh_scan_body", label %"reh_scan_done"
reh_scan_body:
  %".32" = getelementptr [0 x {{i32, i8*}*, {i32, i8*}*}], [0 x {{i32, i8*}*, {i32, i8*}*}]* %".15", i32 0, i64 %".29"
  %".33" = getelementptr {{i32, i8*}*, {i32, i8*}*}, {{i32, i8*}*, {i32, i8*}*}* %".32", i32 0, i32 0
  %".34" = load {i32, i8*}*, {i32, i8*}** %".33"
  %".35" = icmp ne {i32, i8*}* %".34", null
  br i1 %".35", label %"reh_scan_live", label %"reh_scan_dead"
reh_scan_dead:
  %".37" = load i64, i64* %"reh_i"
  %".38" = add i64 %".37", 1
  store i64 %".38", i64* %"reh_i"
  br label %"reh_scan_cond"
reh_scan_live:
  %".41" = getelementptr {{i32, i8*}*, {i32, i8*}*}, {{i32, i8*}*, {i32, i8*}*}* %".32", i32 0, i32 1
  %".42" = load {i32, i8*}*, {i32, i8*}** %".41"
  %".43" = call i64 @"pyobj_hash"({i32, i8*}* %".34")
  %".44" = and i64 %".43", %".20"
  store i64 %".44", i64* %"reh_s"
  br label %"reh_place_cond"
reh_place_cond:
  %".47" = load i64, i64* %"reh_s"
  %".48" = getelementptr i64, i64* %".22", i64 %".47"
  %".49" = load i64, i64* %".48"
  %".50" = icmp ne i64 %".49", 0
  br i1 %".50", label %"reh_place_adv", label %"reh_place_do"
reh_scan_done:
  %".71" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".5", i32 0, i32 2
  store i64 %".20", i64* %".71"
  %".73" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".5", i32 0, i32 3
  store i64* %".22", i64** %".73"
  %".75" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".5", i32 0, i32 4
  store [0 x {{i32, i8*}*, {i32, i8*}*}]* %".25", [0 x {{i32, i8*}*, {i32, i8*}*}]** %".75"
  %".77" = load i64, i64* %"reh_j"
  %".78" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".5", i32 0, i32 1
  store i64 %".77", i64* %".78"
  ret void
reh_place_adv:
  %".52" = add i64 %".47", 1
  %".53" = and i64 %".52", %".20"
  store i64 %".53", i64* %"reh_s"
  br label %"reh_place_cond"
reh_place_do:
  %".56" = load i64, i64* %"reh_j"
  %".57" = getelementptr [0 x {{i32, i8*}*, {i32, i8*}*}], [0 x {{i32, i8*}*, {i32, i8*}*}]* %".25", i32 0, i64 %".56"
  %".58" = getelementptr {{i32, i8*}*, {i32, i8*}*}, {{i32, i8*}*, {i32, i8*}*}* %".57", i32 0, i32 0
  store {i32, i8*}* %".34", {i32, i8*}** %".58"
  %".60" = getelementptr {{i32, i8*}*, {i32, i8*}*}, {{i32, i8*}*, {i32, i8*}*}* %".57", i32 0, i32 1
  store {i32, i8*}* %".42", {i32, i8*}** %".60"
  %".62" = add i64 %".56", 1
  %".63" = getelementptr i64, i64* %".22", i64 %".47"
  store i64 %".62", i64* %".63"
  %".65" = add i64 %".56", 1
  store i64 %".65", i64* %"reh_j"
  %".67" = load i64, i64* %"reh_i"
  %".68" = add i64 %".67", 1
  store i64 %".68", i64* %"reh_i"
  br label %"reh_scan_cond"
}

define {i32, i8*}* @"create_dict"()
{
entry:
  %".2" = call i8* @"malloc"(i64 16)
  %".3" = bitcast i8* %".2" to {i32, i8*}*
  %".4" = getelementptr {i32, i8*}, {i32, i8*}* %".3", i32 0, i32 0
  store i32 5, i32* %".4"
  %".6" = call i8* @"malloc"(i64 40)
  %".7" = bitcast i8* %".6" to {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}*
  %".8" = call i8* @"calloc"(i64 4, i64 8)
  %".9" = bitcast i8* %".8" to i64*
  %".10" = call i8* @"malloc"(i64 64)
  %".11" = bitcast i8* %".10" to [0 x {{i32, i8*}*, {i32, i8*}*}]*
  %".12" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".7", i32 0, i32 0
  store i64 0, i64* %".12"
  %".14" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".7", i32 0, i32 1
  store i64 0, i64* %".14"
  %".16" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".7", i32 0, i32 2
  store i64 3, i64* %".16"
  %".18" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".7", i32 0, i32 3
  store i64* %".9", i64** %".18"
  %".20" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".7", i32 0, i32 4
  store [0 x {{i32, i8*}*, {i32, i8*}*}]* %".11", [0 x {{i32, i8*}*, {i32, i8*}*}]** %".20"
  %".22" = getelementptr {i32, i8*}, {i32, i8*}* %".3", i32 0, i32 1
  store i8* %".6", i8** %".22"
  ret {i32, i8*}* %".3"
}

define {i32, i8*}* @"dict_get_or"({i32, i8*}* %".1", {i32, i8*}* %".2", {i32, i8*}* %".3")
{
entry:
  %".5" = getelementptr [4 x i8], [4 x i8]* @"str.get", i32 0, i32 0
  call void @"pyobj_require_tag"({i32, i8*}* %".1", i64 32, i8* %".5")
  %".7" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".8" = load i8*, i8** %".7"
  %".9" = bitcast i8* %".8" to {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}*
  %".10" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".9", i32 0, i32 0
  %".11" = load i64, i64* %".10"
  %".12" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".9", i32 0, i32 1
  %".13" = load i64, i64* %".12"
  %".14" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".9", i32 0, i32 2
  %".15" = load i64, i64* %".14"
  %".16" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".9", i32 0, i32 3
  %".17" = load i64*, i64** %".16"
  %".18" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".9", i32 0, i32 4
  %".19" = load [0 x {{i32, i8*}*, {i32, i8*}*}]*, [0 x {{i32, i8*}*, {i32, i8*}*}]** %".18"
  %"get_slot" = alloca i64
  %".20" = call i64 @"dict_find_probe"({i32, i8*}* %".1", {i32, i8*}* %".2", i64* %"get_slot")
  %".21" = icmp sge i64 %".20", 0
  br i1 %".21", label %"found", label %"missing"
found:
  %".23" = getelementptr [0 x {{i32, i8*}*, {i32, i8*}*}], [0 x {{i32, i8*}*, {i32, i8*}*}]* %".19", i32 0, i64 %".20"
  %".24" = getelementptr {{i32, i8*}*, {i32, i8*}*}, {{i32, i8*}*, {i32, i8*}*}* %".23", i32 0, i32 1
  %".25" = load {i32, i8*}*, {i32, i8*}** %".24"
  ret {i32, i8*}* %".25"
missing:
  ret {i32, i8*}* %".3"
}

@"str.get" = constant [4 x i8] c"get\00"
define void @"dict_set"({i32, i8*}* %".1", {i32, i8*}* %".2", {i32, i8*}* %".3")
{
entry:
  %".5" = getelementptr [12 x i8], [12 x i8]* @"str._5f_5fsetitem_5f_5f", i32 0, i32 0
  call void @"pyobj_require_tag"({i32, i8*}* %".1", i64 32, i8* %".5")
  %"set_slot" = alloca i64
  br label %"probe"
probe:
  %".8" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".9" = load i8*, i8** %".8"
  %".10" = bitcast i8* %".9" to {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}*
  %".11" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".10", i32 0, i32 0
  %".12" = load i64, i64* %".11"
  %".13" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".10", i32 0, i32 1
  %".14" = load i64, i64* %".13"
  %".15" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".10", i32 0, i32 2
  %".16" = load i64, i64* %".15"
  %".17" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".10", i32 0, i32 3
  %".18" = load i64*, i64** %".17"
  %".19" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".10", i32 0, i32 4
  %".20" = load [0 x {{i32, i8*}*, {i32, i8*}*}]*, [0 x {{i32, i8*}*, {i32, i8*}*}]** %".19"
  %".21" = call i64 @"dict_find_probe"({i32, i8*}* %".1", {i32, i8*}* %".2", i64* %"set_slot")
  %".22" = icmp sge i64 %".21", 0
  br i1 %".22", label %"replace", label %"load_check"
replace:
  %".24" = getelementptr [0 x {{i32, i8*}*, {i32, i8*}*}], [0 x {{i32, i8*}*, {i32, i8*}*}]* %".20", i32 0, i64 %".21"
  %".25" = getelementptr {{i32, i8*}*, {i32, i8*}*}, {{i32, i8*}*, {i32, i8*}*}* %".24", i32 0, i32 1
  store {i32, i8*}* %".3", {i32, i8*}** %".25"
  ret void
load_check:
  %".28" = add i64 %".16", 1
  %".29" = add i64 %".14", 1
  %".30" = mul i64 %".29", 3
  %".31" = mul i64 %".28", 2
  %".32" = icmp sgt i64 %".30", %".31"
  br i1 %".32", label %"do_rehash", label %"insert"
do_rehash:
  call void @"dict_rehash"({i32, i8*}* %".1")
  br label %"insert"
insert:
  %".36" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".37" = load i8*, i8** %".36"
  %".38" = bitcast i8* %".37" to {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}*
  %".39" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".38", i32 0, i32 0
  %".40" = load i64, i64* %".39"
  %".41" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".38", i32 0, i32 1
  %".42" = load i64, i64* %".41"
  %".43" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".38", i32 0, i32 2
  %".44" = load i64, i64* %".43"
  %".45" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".38", i32 0, i32 3
  %".46" = load i64*, i64** %".45"
  %".47" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".38", i32 0, i32 4
  %".48" = load [0 x {{i32, i8*}*, {i32, i8*}*}]*, [0 x {{i32, i8*}*, {i32, i8*}*}]** %".47"
  %".49" = call i64 @"dict_find_probe"({i32, i8*}* %".1", {i32, i8*}* %".2", i64* %"set_slot")
  %".50" = load i64, i64* %"set_slot"
  %".51" = add i64 %".42", 1
  %".52" = getelementptr i64, i64* %".46", i64 %".50"
  store i64 %".51", i64* %".52"
  %".54" = getelementptr [0 x {{i32, i8*}*, {i32, i8*}*}], [0 x {{i32, i8*}*, {i32, i8*}*}]* %".48", i32 0, i64 %".42"
  %".55" = getelementptr {{i32, i8*}*, {i32, i8*}*}, {{i32, i8*}*, {i32, i8*}*}* %".54", i32 0, i32 0
  store {i32, i8*}* %".2", {i32, i8*}** %".55"
  %".57" = getelementptr {{i32, i8*}*, {i32, i8*}*}, {{i32, i8*}*, {i32, i8*}*}* %".54", i32 0, i32 1
  store {i32, i8*}* %".3", {i32, i8*}** %".57"
  %".59" = add i64 %".42", 1
  %".60" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".38", i32 0, i32 1
  store i64 %".59", i64* %".60"
  %".62" = add i64 %".40", 1
  %".63" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".38", i32 0, i32 0
  store i64 %".62", i64* %".63"
  ret void
}

@"str._5f_5fsetitem_5f_5f" = constant [12 x i8] c"__setitem__\00"
define {i32, i8*}* @"dict_pop"({i32, i8*}* %".1", {i32, i8*}* %".2", {i32, i8*}* %".3")
{
entry:
  %".5" = getelementptr [12 x i8], [12 x i8]* @"str._5f_5fdelitem_5f_5f", i32 0, i32 0
  call void @"pyobj_require_tag"({i32, i8*}* %".1", i64 32, i8* %".5")
  %".7" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".8" = load i8*, i8** %".7"
  %".9" = bitcast i8* %".8" to {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}*
  %".10" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".9", i32 0, i32 0
  %".11" = load i64, i64* %".10"
  %".12" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".9", i32 0, i32 1
  %".13" = load i64, i64* %".12"
  %".14" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".9", i32 0, i32 2
  %".15" = load i64, i64* %".14"
  %".16" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".9", i32 0, i32 3
  %".17" = load i64*, i64** %".16"
  %".18" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".9", i32 0, i32 4
  %".19" = load [0 x {{i32, i8*}*, {i32, i8*}*}]*, [0 x {{i32, i8*}*, {i32, i8*}*}]** %".18"
  %"pop_slot" = alloca i64
  %".20" = call i64 @"dict_find_probe"({i32, i8*}* %".1", {i32, i8*}* %".2", i64* %"pop_slot")
  %".21" = icmp sge i64 %".20", 0
  br i1 %".21", label %"found", label %"missing"
found:
  %".23" = getelementptr [0 x {{i32, i8*}*, {i32, i8*}*}], [0 x {{i32, i8*}*, {i32, i8*}*}]* %".19", i32 0, i64 %".20"
  %".24" = getelementptr {{i32, i8*}*, {i32, i8*}*}, {{i32, i8*}*, {i32, i8*}*}* %".23", i32 0, i32 1
  %".25" = load {i32, i8*}*, {i32, i8*}** %".24"
  %".26" = getelementptr {{i32, i8*}*, {i32, i8*}*}, {{i32, i8*}*, {i32, i8*}*}* %".23", i32 0, i32 0
  store {i32, i8*}* null, {i32, i8*}** %".26"
  %".28" = load i64, i64* %"pop_slot"
  %".29" = getelementptr i64, i64* %".17", i64 %".28"
  store i64 -1, i64* %".29"
  %".31" = sub i64 %".11", 1
  %".32" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".9", i32 0, i32 0
  store i64 %".31", i64* %".32"
  ret {i32, i8*}* %".25"
missing:
  %".35" = icmp ne {i32, i8*}* %".3", null
  br i1 %".35", label %"pop_defret", label %"pop_keyerr"
pop_keyerr:
  %".37" = icmp eq {i32, i8*}* %".2", null
  %".38" = getelementptr [15 x i8], [15 x i8]* @"str.KeyError_3a_20None", i32 0, i32 0
  %".39" = getelementptr [24 x i8], [24 x i8]* @"str.KeyError_3a_20key_20not_20found", i32 0, i32 0
  %".40" = select  i1 %".37", i8* %".38", i8* %".39"
  call void @"silu_panic"(i8* %".40")
  unreachable
pop_defret:
  ret {i32, i8*}* %".3"
}

@"str._5f_5fdelitem_5f_5f" = constant [12 x i8] c"__delitem__\00"
@"str.KeyError_3a_20None" = constant [15 x i8] c"KeyError: None\00"
@"str.KeyError_3a_20key_20not_20found" = constant [24 x i8] c"KeyError: key not found\00"
define {i32, i8*}* @"dict_pop_def"({i32, i8*}* %".1", {i32, i8*}* %".2", {i32, i8*}* %".3")
{
entry:
  %".5" = getelementptr [4 x i8], [4 x i8]* @"str.pop", i32 0, i32 0
  call void @"pyobj_require_tag"({i32, i8*}* %".1", i64 32, i8* %".5")
  %".7" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".8" = load i8*, i8** %".7"
  %".9" = bitcast i8* %".8" to {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}*
  %".10" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".9", i32 0, i32 0
  %".11" = load i64, i64* %".10"
  %".12" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".9", i32 0, i32 1
  %".13" = load i64, i64* %".12"
  %".14" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".9", i32 0, i32 2
  %".15" = load i64, i64* %".14"
  %".16" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".9", i32 0, i32 3
  %".17" = load i64*, i64** %".16"
  %".18" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".9", i32 0, i32 4
  %".19" = load [0 x {{i32, i8*}*, {i32, i8*}*}]*, [0 x {{i32, i8*}*, {i32, i8*}*}]** %".18"
  %"popd_slot" = alloca i64
  %".20" = call i64 @"dict_find_probe"({i32, i8*}* %".1", {i32, i8*}* %".2", i64* %"popd_slot")
  %".21" = icmp sge i64 %".20", 0
  br i1 %".21", label %"found", label %"missing"
found:
  %".23" = getelementptr [0 x {{i32, i8*}*, {i32, i8*}*}], [0 x {{i32, i8*}*, {i32, i8*}*}]* %".19", i32 0, i64 %".20"
  %".24" = getelementptr {{i32, i8*}*, {i32, i8*}*}, {{i32, i8*}*, {i32, i8*}*}* %".23", i32 0, i32 1
  %".25" = load {i32, i8*}*, {i32, i8*}** %".24"
  %".26" = getelementptr {{i32, i8*}*, {i32, i8*}*}, {{i32, i8*}*, {i32, i8*}*}* %".23", i32 0, i32 0
  store {i32, i8*}* null, {i32, i8*}** %".26"
  %".28" = load i64, i64* %"popd_slot"
  %".29" = getelementptr i64, i64* %".17", i64 %".28"
  store i64 -1, i64* %".29"
  %".31" = sub i64 %".11", 1
  %".32" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".9", i32 0, i32 0
  store i64 %".31", i64* %".32"
  ret {i32, i8*}* %".25"
missing:
  ret {i32, i8*}* %".3"
}

@"str.pop" = constant [4 x i8] c"pop\00"
define i1 @"pyobj_contains"({i32, i8*}* %".1", {i32, i8*}* %".2")
{
entry:
  %".4" = getelementptr [49 x i8], [49 x i8]* @"str.TypeError_3a_20argument_20of_20type_20_27_25s_27_20is_20not_20iterable", i32 0, i32 0
  %".5" = icmp ne {i32, i8*}* %".1", null
  br i1 %".5", label %"ct_have", label %"ct_null"
str_check:
  %".14" = icmp eq i32 %".11", 2
  br i1 %".14", label %"str_case", label %"list_check"
list_check:
  %".16" = icmp eq i32 %".11", 8
  %".17" = icmp eq i32 %".11", 4
  %".18" = icmp eq i32 %".11", 9
  %".19" = or i1 %".17", %".18"
  br i1 %".16", label %"set_case", label %"list_gate"
dict_case:
  %"contains_slot" = alloca i64
  %".24" = call i64 @"dict_find_probe"({i32, i8*}* %".1", {i32, i8*}* %".2", i64* %"contains_slot")
  %".25" = icmp sge i64 %".24", 0
  ret i1 %".25"
str_case:
  %".27" = call {i32, i8*}* @"str_find"({i32, i8*}* %".1", {i32, i8*}* %".2")
  %".28" = getelementptr {i32, i8*}, {i32, i8*}* %".27", i32 0, i32 1
  %".29" = load i8*, i8** %".28"
  %".30" = bitcast i8* %".29" to i64*
  %".31" = load i64, i64* %".30"
  %".32" = icmp sge i64 %".31", 0
  ret i1 %".32"
list_case:
  %".34" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".35" = load i8*, i8** %".34"
  %".36" = bitcast i8* %".35" to {i64, i64, {i32, i8*}**}*
  %".37" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".36", i32 0, i32 0
  %".38" = load i64, i64* %".37"
  %".39" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".36", i32 0, i32 2
  %".40" = load {i32, i8*}**, {i32, i8*}*** %".39"
  %"contains_i" = alloca i64
  store i64 0, i64* %"contains_i"
  br label %"contains_cond"
contains_cond:
  %".43" = load i64, i64* %"contains_i"
  %".44" = icmp slt i64 %".43", %".38"
  br i1 %".44", label %"contains_body", label %"contains_miss"
contains_body:
  %".46" = getelementptr {i32, i8*}*, {i32, i8*}** %".40", i64 %".43"
  %".47" = load {i32, i8*}*, {i32, i8*}** %".46"
  %".48" = call {i32, i8*}* @"pyobj_eq"({i32, i8*}* %".47", {i32, i8*}* %".2")
  %".49" = getelementptr {i32, i8*}, {i32, i8*}* %".48", i32 0, i32 1
  %".50" = load i8*, i8** %".49"
  %".51" = bitcast i8* %".50" to i64*
  %".52" = load i64, i64* %".51"
  %".53" = icmp eq {i32, i8*}* %".47", %".2"
  %".54" = icmp ne i64 %".52", 0
  %".55" = or i1 %".53", %".54"
  br i1 %".55", label %"contains_hit", label %"contains_step"
contains_hit:
  ret i1 1
contains_step:
  %".58" = add i64 %".43", 1
  store i64 %".58", i64* %"contains_i"
  br label %"contains_cond"
contains_miss:
  ret i1 0
type_error:
  %".62" = getelementptr [44 x i8], [44 x i8]* @"str.TypeError_3a_20argument_20of_20type_20is_20not_20iterable", i32 0, i32 0
  call void @"silu_panic"(i8* %".62")
  unreachable
ct_null:
  %".7" = getelementptr [1 x i8], [1 x i8]* @"str.", i32 0, i32 0
  call void @"pyobj_panic_fmt"({i32, i8*}* %".1", i8* %".4", i8* %".7")
  unreachable
ct_have:
  %".10" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 0
  %".11" = load i32, i32* %".10"
  %".12" = icmp eq i32 %".11", 5
  br i1 %".12", label %"dict_case", label %"str_check"
set_case:
  call void @"pyobj_hash_key"({i32, i8*}* %".2")
  br label %"list_case"
list_gate:
  br i1 %".19", label %"list_case", label %"type_error"
}

@"str.TypeError_3a_20argument_20of_20type_20_27_25s_27_20is_20not_20iterable" = constant [49 x i8] c"TypeError: argument of type '%s' is not iterable\00"
@"str.TypeError_3a_20argument_20of_20type_20is_20not_20iterable" = constant [44 x i8] c"TypeError: argument of type is not iterable\00"
define {i32, i8*}* @"create_set"()
{
entry:
  %".2" = call i8* @"malloc"(i64 16)
  %".3" = bitcast i8* %".2" to {i32, i8*}*
  %".4" = getelementptr {i32, i8*}, {i32, i8*}* %".3", i32 0, i32 0
  store i32 8, i32* %".4"
  %".6" = call i8* @"malloc"(i64 24)
  %".7" = bitcast i8* %".6" to {i64, i64, {i32, i8*}**}*
  %".8" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".7", i32 0, i32 0
  store i64 0, i64* %".8"
  %".10" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".7", i32 0, i32 1
  store i64 0, i64* %".10"
  %".12" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".7", i32 0, i32 2
  store {i32, i8*}** null, {i32, i8*}*** %".12"
  %".14" = getelementptr {i32, i8*}, {i32, i8*}* %".3", i32 0, i32 1
  store i8* %".6", i8** %".14"
  ret {i32, i8*}* %".3"
}

define {i32, i8*}* @"pyobj_set_discard"({i32, i8*}* %".1", {i32, i8*}* %".2")
{
sd_entry:
  %".4" = getelementptr [8 x i8], [8 x i8]* @"str.discard", i32 0, i32 0
  call void @"pyobj_require_tag"({i32, i8*}* %".1", i64 256, i8* %".4")
  call void @"pyobj_hash_key"({i32, i8*}* %".2")
  %".7" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".8" = load i8*, i8** %".7"
  %".9" = bitcast i8* %".8" to {i64, i64, {i32, i8*}**}*
  %".10" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".9", i32 0, i32 0
  %".11" = load i64, i64* %".10"
  br label %"sd_loop"
sd_loop:
  %".13" = phi  i64 [0, %"sd_entry"], [%".22", %"sd_next"]
  %".14" = icmp slt i64 %".13", %".11"
  br i1 %".14", label %"sd_body", label %"sd_done"
sd_shift:
  %".24" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".9", i32 0, i32 2
  %".25" = load {i32, i8*}**, {i32, i8*}*** %".24"
  %".26" = add i64 %".13", 1
  %".27" = getelementptr {i32, i8*}*, {i32, i8*}** %".25", i64 %".26"
  %".28" = getelementptr {i32, i8*}*, {i32, i8*}** %".25", i64 %".13"
  %".29" = add i64 %".13", 1
  %".30" = sub i64 %".11", %".29"
  %".31" = bitcast {i32, i8*}** %".28" to i8*
  %".32" = bitcast {i32, i8*}** %".27" to i8*
  %".33" = mul i64 %".30", 8
  call void @"llvm.memmove.p0i8.p0i8.i64"(i8* %".31", i8* %".32", i64 %".33", i1 0)
  %".35" = sub i64 %".11", 1
  %".36" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".9", i32 0, i32 0
  store i64 %".35", i64* %".36"
  br label %"sd_done"
sd_done:
  ret {i32, i8*}* %".1"
sd_body:
  %".16" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".9", i32 0, i32 2
  %".17" = load {i32, i8*}**, {i32, i8*}*** %".16"
  %".18" = getelementptr {i32, i8*}*, {i32, i8*}** %".17", i64 %".13"
  %".19" = load {i32, i8*}*, {i32, i8*}** %".18"
  %".20" = call i1 @"pyobj_same_or_eq"({i32, i8*}* %".19", {i32, i8*}* %".2")
  br i1 %".20", label %"sd_shift", label %"sd_next"
sd_next:
  %".22" = add i64 %".13", 1
  br label %"sd_loop"
}

@"str.discard" = constant [8 x i8] c"discard\00"
define {i32, i8*}* @"pyobj_set_add"({i32, i8*}* %".1", {i32, i8*}* %".2")
{
entry:
  %".4" = getelementptr [4 x i8], [4 x i8]* @"str.add", i32 0, i32 0
  call void @"pyobj_require_tag"({i32, i8*}* %".1", i64 256, i8* %".4")
  %".6" = call i1 @"pyobj_contains"({i32, i8*}* %".1", {i32, i8*}* %".2")
  br i1 %".6", label %"sa_done", label %"sa_add"
sa_add:
  %".8" = call {i32, i8*}* @"pyobj_push"({i32, i8*}* %".1", {i32, i8*}* %".2")
  br label %"sa_done"
sa_done:
  ret {i32, i8*}* %".1"
}

@"str.add" = constant [4 x i8] c"add\00"
define {i32, i8*}* @"pyobj_str_conv"({i32, i8*}* %".1")
{
entry:
  %".3" = icmp eq {i32, i8*}* %".1", null
  br i1 %".3", label %"str_null", label %"dispatch"
str_float:
  %".24" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".25" = load i8*, i8** %".24"
  %".26" = bitcast i8* %".25" to double*
  %".27" = load double, double* %".26"
  %".28" = bitcast i8* %".25" to i64*
  %".29" = load i64, i64* %".28"
  %".30" = sitofp i64 %".29" to double
  %".31" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 0
  %".32" = load i32, i32* %".31"
  %".33" = icmp eq i32 %".32", 1
  %".34" = select  i1 %".33", double %".27", double %".30"
  %".35" = call i8* @"float_repr"(double %".34")
  %".36" = call i64 @"strlen"(i8* %".35")
  %".37" = trunc i64 %".36" to i32
  %".38" = call {i32, i8*}* @"create_str"(i8* %".35", i32 %".37")
  ret {i32, i8*}* %".38"
str_bool:
  %".41" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".42" = load i8*, i8** %".41"
  %".43" = bitcast i8* %".42" to i64*
  %".44" = load i64, i64* %".43"
  %".45" = icmp ne i64 %".44", 0
  %".46" = getelementptr [5 x i8], [5 x i8]* @"str.True", i32 0, i32 0
  %".47" = getelementptr [6 x i8], [6 x i8]* @"str.False", i32 0, i32 0
  %".48" = select  i1 %".45", i8* %".46", i8* %".47"
  %".49" = select  i1 %".45", i32 4, i32 5
  %".50" = call {i32, i8*}* @"create_str"(i8* %".48", i32 %".49")
  ret {i32, i8*}* %".50"
str_str:
  ret {i32, i8*}* %".1"
str_fail:
  %".52" = getelementptr [47 x i8], [47 x i8]* @"str.TypeError_3a_20str_28_29_20of_20this_20type_20is_20not_20supported", i32 0, i32 0
  call void @"silu_panic"(i8* %".52")
  unreachable
str_null:
  %".5" = getelementptr [5 x i8], [5 x i8]* @"str.None", i32 0, i32 0
  %".6" = call {i32, i8*}* @"create_str"(i8* %".5", i32 4)
  ret {i32, i8*}* %".6"
dispatch:
  %".8" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 0
  %".9" = load i32, i32* %".8"
  switch i32 %".9", label %"str_fail" [i32 0, label %"str_int" i32 1, label %"str_float" i32 2, label %"str_str" i32 3, label %"str_bool" i32 6, label %"str_null" i32 4, label %"str_repr" i32 5, label %"str_repr" i32 8, label %"str_repr" i32 9, label %"str_repr"]
str_int:
  %".13" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".14" = load i8*, i8** %".13"
  %".15" = bitcast i8* %".14" to i64*
  %".16" = load i64, i64* %".15"
  %".17" = call i8* @"malloc"(i64 24)
  %".18" = getelementptr [5 x i8], [5 x i8]* @"str._25lld", i32 0, i32 0
  %".19" = call i32 (i8*, i64, i8*, ...) @"snprintf"(i8* %".17", i64 24, i8* %".18", i64 %".16")
  %".20" = call i64 @"strlen"(i8* %".17")
  %".21" = trunc i64 %".20" to i32
  %".22" = call {i32, i8*}* @"create_str"(i8* %".17", i32 %".21")
  ret {i32, i8*}* %".22"
str_repr:
  %".11" = call {i32, i8*}* @"pyobj_repr_value"({i32, i8*}* %".1")
  ret {i32, i8*}* %".11"
}

define {i32, i8*}* @"pyobj_repr_value"({i32, i8*}* %".1")
{
rv_entry:
  %".3" = getelementptr [1 x i8], [1 x i8]* @"str.", i32 0, i32 0
  %".4" = call i8* @"rawstr_new_copy"(i8* %".3", i64 0)
  call void @"pyobj_repr_append"(i8* %".4", {i32, i8*}* %".1")
  %".6" = bitcast i8* %".4" to {i64, i64, i8*, i64}*
  %".7" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".6", i32 0, i32 0
  %".8" = load i64, i64* %".7"
  %".9" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".6", i32 0, i32 2
  %".10" = load i8*, i8** %".9"
  %".11" = trunc i64 %".8" to i32
  %".12" = call {i32, i8*}* @"create_str"(i8* %".10", i32 %".11")
  ret {i32, i8*}* %".12"
}

@"str._25lld" = constant [5 x i8] c"%lld\00"
@"str.TypeError_3a_20str_28_29_20of_20this_20type_20is_20not_20supported" = constant [47 x i8] c"TypeError: str() of this type is not supported\00"
declare i32 @"getchar"()

declare i8* @"realloc"(i8* %".1", i64 %".2")

define {i32, i8*}* @"pyobj_input"()
{
entry:
  %"in_cap" = alloca i64
  %"in_len" = alloca i64
  %"in_buf" = alloca i8*
  store i64 64, i64* %"in_cap"
  store i64 0, i64* %"in_len"
  %".4" = call i8* @"malloc"(i64 64)
  store i8* %".4", i8** %"in_buf"
  br label %"read_cond"
read_cond:
  %".7" = call i32 @"getchar"()
  %".8" = icmp eq i32 %".7", -1
  %".9" = icmp eq i32 %".7", 10
  %".10" = or i1 %".8", %".9"
  br i1 %".10", label %"read_eof", label %"read_body"
read_body:
  %".12" = load i64, i64* %"in_len"
  %".13" = load i64, i64* %"in_cap"
  %".14" = icmp eq i64 %".12", %".13"
  br i1 %".14", label %"read_grow", label %"read_store"
read_eof:
  %".30" = load i8*, i8** %"in_buf"
  %".31" = load i64, i64* %"in_len"
  %".32" = trunc i64 %".31" to i32
  %".33" = call {i32, i8*}* @"create_str"(i8* %".30", i32 %".32")
  ret {i32, i8*}* %".33"
read_grow:
  %".16" = mul i64 %".13", 2
  %".17" = load i8*, i8** %"in_buf"
  %".18" = call i8* @"realloc"(i8* %".17", i64 %".16")
  store i64 %".16", i64* %"in_cap"
  store i8* %".18", i8** %"in_buf"
  br label %"read_store"
read_store:
  %".22" = load i8*, i8** %"in_buf"
  %".23" = load i64, i64* %"in_len"
  %".24" = trunc i32 %".7" to i8
  %".25" = getelementptr i8, i8* %".22", i64 %".23"
  store i8 %".24", i8* %".25"
  %".27" = add i64 %".23", 1
  store i64 %".27", i64* %"in_len"
  br label %"read_cond"
}

define {i32, i8*}* @"pyobj_read_stdin"()
{
entry:
  %"rs_cap" = alloca i64
  %"rs_len" = alloca i64
  %"rs_buf" = alloca i8*
  store i64 4096, i64* %"rs_cap"
  store i64 0, i64* %"rs_len"
  %".4" = call i8* @"malloc"(i64 4096)
  store i8* %".4", i8** %"rs_buf"
  br label %"rs_cond"
rs_cond:
  %".7" = call i32 @"getchar"()
  %".8" = icmp eq i32 %".7", -1
  br i1 %".8", label %"rs_done", label %"rs_body"
rs_body:
  %".10" = load i64, i64* %"rs_len"
  %".11" = load i64, i64* %"rs_cap"
  %".12" = icmp eq i64 %".10", %".11"
  br i1 %".12", label %"rs_grow", label %"rs_store"
rs_grow:
  %".14" = mul i64 %".11", 2
  %".15" = load i8*, i8** %"rs_buf"
  %".16" = call i8* @"realloc"(i8* %".15", i64 %".14")
  store i64 %".14", i64* %"rs_cap"
  store i8* %".16", i8** %"rs_buf"
  br label %"rs_store"
rs_store:
  %".20" = trunc i32 %".7" to i8
  %".21" = load i8*, i8** %"rs_buf"
  %".22" = load i64, i64* %"rs_len"
  %".23" = getelementptr i8, i8* %".21", i64 %".22"
  store i8 %".20", i8* %".23"
  %".25" = load i64, i64* %"rs_len"
  %".26" = add i64 %".25", 1
  store i64 %".26", i64* %"rs_len"
  br label %"rs_cond"
rs_done:
  %".29" = load i8*, i8** %"rs_buf"
  %".30" = load i64, i64* %"rs_len"
  %".31" = trunc i64 %".30" to i32
  %".32" = call {i32, i8*}* @"create_str"(i8* %".29", i32 %".31")
  ret {i32, i8*}* %".32"
}

declare i8* @"fopen"(i8* %".1", i8* %".2")

declare i64 @"fread"(i8* %".1", i64 %".2", i64 %".3", i8* %".4")

declare i32 @"fseek"(i8* %".1", i64 %".2", i32 %".3")

declare i64 @"ftell"(i8* %".1")

declare i32 @"fclose"(i8* %".1")

define {i32, i8*}* @"pyobj_read_file"(i8* %".1", i64 %".2")
{
entry:
  %".4" = add i64 %".2", 1
  %".5" = call i8* @"malloc"(i64 %".4")
  call void @"llvm.memcpy.p0i8.p0i8.i64"(i8* %".5", i8* %".1", i64 %".2", i1 0)
  %".7" = getelementptr i8, i8* %".5", i64 %".2"
  store i8 0, i8* %".7"
  %".9" = getelementptr [2 x i8], [2 x i8]* @"str.r", i32 0, i32 0
  %".10" = call i8* @"fopen"(i8* %".5", i8* %".9")
  %".11" = icmp eq i8* %".10", null
  br i1 %".11", label %"rf_fail", label %"rf_ok"
rf_fail:
  %".13" = getelementptr [26 x i8], [26 x i8]* @"str.OSError_3a_20cannot_20open_20file", i32 0, i32 0
  call void @"silu_panic"(i8* %".13")
  unreachable
rf_ok:
  %".16" = call i32 @"fseek"(i8* %".10", i64 0, i32 2)
  %".17" = call i64 @"ftell"(i8* %".10")
  %".18" = call i32 @"fseek"(i8* %".10", i64 0, i32 0)
  %".19" = add i64 %".17", 1
  %".20" = call i8* @"malloc"(i64 %".19")
  %".21" = call i64 @"fread"(i8* %".20", i64 1, i64 %".17", i8* %".10")
  %".22" = call i32 @"fclose"(i8* %".10")
  %".23" = trunc i64 %".17" to i32
  %".24" = call {i32, i8*}* @"create_str"(i8* %".20", i32 %".23")
  ret {i32, i8*}* %".24"
}

@"str.r" = constant [2 x i8] c"r\00"
@"str.OSError_3a_20cannot_20open_20file" = constant [26 x i8] c"OSError: cannot open file\00"
define i1 @"silu_path_exists"(i8* %".1", i64 %".2")
{
pe_entry:
  %".4" = add i64 %".2", 1
  %".5" = call i8* @"malloc"(i64 %".4")
  call void @"llvm.memcpy.p0i8.p0i8.i64"(i8* %".5", i8* %".1", i64 %".2", i1 0)
  %".7" = getelementptr i8, i8* %".5", i64 %".2"
  store i8 0, i8* %".7"
  %".9" = getelementptr [2 x i8], [2 x i8]* @"str.r", i32 0, i32 0
  %".10" = call i8* @"fopen"(i8* %".5", i8* %".9")
  %".11" = icmp eq i8* %".10", null
  br i1 %".11", label %"pe_no", label %"pe_yes"
pe_yes:
  %".13" = call i32 @"fclose"(i8* %".10")
  ret i1 1
pe_no:
  ret i1 0
}

define void @"dict_clear_entries"({i32, i8*}* %".1")
{
entry:
  %".3" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".4" = load i8*, i8** %".3"
  %".5" = bitcast i8* %".4" to {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}*
  %".6" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".5", i32 0, i32 0
  %".7" = load i64, i64* %".6"
  %".8" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".5", i32 0, i32 1
  %".9" = load i64, i64* %".8"
  %".10" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".5", i32 0, i32 2
  %".11" = load i64, i64* %".10"
  %".12" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".5", i32 0, i32 3
  %".13" = load i64*, i64** %".12"
  %".14" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".5", i32 0, i32 4
  %".15" = load [0 x {{i32, i8*}*, {i32, i8*}*}]*, [0 x {{i32, i8*}*, {i32, i8*}*}]** %".14"
  %".16" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".5", i32 0, i32 0
  store i64 0, i64* %".16"
  %".18" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".5", i32 0, i32 1
  store i64 0, i64* %".18"
  %"wipe_i" = alloca i64
  store i64 0, i64* %"wipe_i"
  br label %"wipe_cond"
wipe_cond:
  %".22" = load i64, i64* %"wipe_i"
  %".23" = icmp sle i64 %".22", %".11"
  br i1 %".23", label %"wipe_body", label %"wipe_done"
wipe_body:
  %".25" = getelementptr i64, i64* %".13", i64 %".22"
  store i64 0, i64* %".25"
  %".27" = add i64 %".22", 1
  store i64 %".27", i64* %"wipe_i"
  br label %"wipe_cond"
wipe_done:
  ret void
}

define {i32, i8*}* @"dict_setdefault"({i32, i8*}* %".1", {i32, i8*}* %".2", {i32, i8*}* %".3")
{
entry:
  %".5" = getelementptr [11 x i8], [11 x i8]* @"str.setdefault", i32 0, i32 0
  call void @"pyobj_require_tag"({i32, i8*}* %".1", i64 32, i8* %".5")
  %".7" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".8" = load i8*, i8** %".7"
  %".9" = bitcast i8* %".8" to {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}*
  %".10" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".9", i32 0, i32 0
  %".11" = load i64, i64* %".10"
  %".12" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".9", i32 0, i32 1
  %".13" = load i64, i64* %".12"
  %".14" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".9", i32 0, i32 2
  %".15" = load i64, i64* %".14"
  %".16" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".9", i32 0, i32 3
  %".17" = load i64*, i64** %".16"
  %".18" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".9", i32 0, i32 4
  %".19" = load [0 x {{i32, i8*}*, {i32, i8*}*}]*, [0 x {{i32, i8*}*, {i32, i8*}*}]** %".18"
  %"sd_slot" = alloca i64
  %".20" = call i64 @"dict_find_probe"({i32, i8*}* %".1", {i32, i8*}* %".2", i64* %"sd_slot")
  %".21" = icmp sge i64 %".20", 0
  br i1 %".21", label %"found", label %"insert"
found:
  %".23" = getelementptr [0 x {{i32, i8*}*, {i32, i8*}*}], [0 x {{i32, i8*}*, {i32, i8*}*}]* %".19", i32 0, i64 %".20"
  %".24" = getelementptr {{i32, i8*}*, {i32, i8*}*}, {{i32, i8*}*, {i32, i8*}*}* %".23", i32 0, i32 1
  %".25" = load {i32, i8*}*, {i32, i8*}** %".24"
  ret {i32, i8*}* %".25"
insert:
  call void @"dict_set"({i32, i8*}* %".1", {i32, i8*}* %".2", {i32, i8*}* %".3")
  ret {i32, i8*}* %".3"
}

@"str.setdefault" = constant [11 x i8] c"setdefault\00"
define {i32, i8*}* @"dict_items_rt"({i32, i8*}* %".1")
{
entry:
  %".3" = getelementptr [6 x i8], [6 x i8]* @"str.items", i32 0, i32 0
  call void @"pyobj_require_tag"({i32, i8*}* %".1", i64 32, i8* %".3")
  %".5" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".6" = load i8*, i8** %".5"
  %".7" = bitcast i8* %".6" to {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}*
  %".8" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".7", i32 0, i32 0
  %".9" = load i64, i64* %".8"
  %".10" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".7", i32 0, i32 1
  %".11" = load i64, i64* %".10"
  %".12" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".7", i32 0, i32 2
  %".13" = load i64, i64* %".12"
  %".14" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".7", i32 0, i32 3
  %".15" = load i64*, i64** %".14"
  %".16" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".7", i32 0, i32 4
  %".17" = load [0 x {{i32, i8*}*, {i32, i8*}*}]*, [0 x {{i32, i8*}*, {i32, i8*}*}]** %".16"
  %".18" = call {i32, i8*}* @"create_list"()
  %"dict_items_rt_i" = alloca i64
  store i64 0, i64* %"dict_items_rt_i"
  br label %"dict_items_rt_cond"
dict_items_rt_cond:
  %".21" = load i64, i64* %"dict_items_rt_i"
  %".22" = icmp slt i64 %".21", %".11"
  br i1 %".22", label %"dict_items_rt_body", label %"dict_items_rt_done"
dict_items_rt_body:
  %".24" = load i64, i64* %"dict_items_rt_i"
  %".25" = getelementptr [0 x {{i32, i8*}*, {i32, i8*}*}], [0 x {{i32, i8*}*, {i32, i8*}*}]* %".17", i32 0, i64 %".24"
  %".26" = getelementptr {{i32, i8*}*, {i32, i8*}*}, {{i32, i8*}*, {i32, i8*}*}* %".25", i32 0, i32 0
  %".27" = load {i32, i8*}*, {i32, i8*}** %".26"
  %".28" = getelementptr {{i32, i8*}*, {i32, i8*}*}, {{i32, i8*}*, {i32, i8*}*}* %".25", i32 0, i32 1
  %".29" = load {i32, i8*}*, {i32, i8*}** %".28"
  %".30" = icmp ne {i32, i8*}* %".27", null
  br i1 %".30", label %"dict_items_rt_live", label %"dict_items_rt_step"
dict_items_rt_done:
  ret {i32, i8*}* %".18"
dict_items_rt_live:
  %".32" = call {i32, i8*}* @"create_tuple"()
  %".33" = call {i32, i8*}* @"pyobj_push"({i32, i8*}* %".32", {i32, i8*}* %".27")
  %".34" = call {i32, i8*}* @"pyobj_push"({i32, i8*}* %".32", {i32, i8*}* %".29")
  %".35" = call {i32, i8*}* @"pyobj_push"({i32, i8*}* %".18", {i32, i8*}* %".32")
  br label %"dict_items_rt_step"
dict_items_rt_step:
  %".37" = load i64, i64* %"dict_items_rt_i"
  %".38" = add i64 %".37", 1
  store i64 %".38", i64* %"dict_items_rt_i"
  br label %"dict_items_rt_cond"
}

@"str.items" = constant [6 x i8] c"items\00"
define {i32, i8*}* @"dict_keys_rt"({i32, i8*}* %".1")
{
entry:
  %".3" = getelementptr [5 x i8], [5 x i8]* @"str.keys", i32 0, i32 0
  call void @"pyobj_require_tag"({i32, i8*}* %".1", i64 32, i8* %".3")
  %".5" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".6" = load i8*, i8** %".5"
  %".7" = bitcast i8* %".6" to {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}*
  %".8" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".7", i32 0, i32 0
  %".9" = load i64, i64* %".8"
  %".10" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".7", i32 0, i32 1
  %".11" = load i64, i64* %".10"
  %".12" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".7", i32 0, i32 2
  %".13" = load i64, i64* %".12"
  %".14" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".7", i32 0, i32 3
  %".15" = load i64*, i64** %".14"
  %".16" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".7", i32 0, i32 4
  %".17" = load [0 x {{i32, i8*}*, {i32, i8*}*}]*, [0 x {{i32, i8*}*, {i32, i8*}*}]** %".16"
  %".18" = call {i32, i8*}* @"create_list"()
  %"dict_keys_rt_i" = alloca i64
  store i64 0, i64* %"dict_keys_rt_i"
  br label %"dict_keys_rt_cond"
dict_keys_rt_cond:
  %".21" = load i64, i64* %"dict_keys_rt_i"
  %".22" = icmp slt i64 %".21", %".11"
  br i1 %".22", label %"dict_keys_rt_body", label %"dict_keys_rt_done"
dict_keys_rt_body:
  %".24" = load i64, i64* %"dict_keys_rt_i"
  %".25" = getelementptr [0 x {{i32, i8*}*, {i32, i8*}*}], [0 x {{i32, i8*}*, {i32, i8*}*}]* %".17", i32 0, i64 %".24"
  %".26" = getelementptr {{i32, i8*}*, {i32, i8*}*}, {{i32, i8*}*, {i32, i8*}*}* %".25", i32 0, i32 0
  %".27" = load {i32, i8*}*, {i32, i8*}** %".26"
  %".28" = getelementptr {{i32, i8*}*, {i32, i8*}*}, {{i32, i8*}*, {i32, i8*}*}* %".25", i32 0, i32 1
  %".29" = load {i32, i8*}*, {i32, i8*}** %".28"
  %".30" = icmp ne {i32, i8*}* %".27", null
  br i1 %".30", label %"dict_keys_rt_live", label %"dict_keys_rt_step"
dict_keys_rt_done:
  ret {i32, i8*}* %".18"
dict_keys_rt_live:
  %".32" = call {i32, i8*}* @"list_append"({i32, i8*}* %".18", {i32, i8*}* %".27")
  br label %"dict_keys_rt_step"
dict_keys_rt_step:
  %".34" = load i64, i64* %"dict_keys_rt_i"
  %".35" = add i64 %".34", 1
  store i64 %".35", i64* %"dict_keys_rt_i"
  br label %"dict_keys_rt_cond"
}

@"str.keys" = constant [5 x i8] c"keys\00"
define {i32, i8*}* @"dict_values_rt"({i32, i8*}* %".1")
{
entry:
  %".3" = getelementptr [7 x i8], [7 x i8]* @"str.values", i32 0, i32 0
  call void @"pyobj_require_tag"({i32, i8*}* %".1", i64 32, i8* %".3")
  %".5" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".6" = load i8*, i8** %".5"
  %".7" = bitcast i8* %".6" to {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}*
  %".8" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".7", i32 0, i32 0
  %".9" = load i64, i64* %".8"
  %".10" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".7", i32 0, i32 1
  %".11" = load i64, i64* %".10"
  %".12" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".7", i32 0, i32 2
  %".13" = load i64, i64* %".12"
  %".14" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".7", i32 0, i32 3
  %".15" = load i64*, i64** %".14"
  %".16" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".7", i32 0, i32 4
  %".17" = load [0 x {{i32, i8*}*, {i32, i8*}*}]*, [0 x {{i32, i8*}*, {i32, i8*}*}]** %".16"
  %".18" = call {i32, i8*}* @"create_list"()
  %"dict_values_rt_i" = alloca i64
  store i64 0, i64* %"dict_values_rt_i"
  br label %"dict_values_rt_cond"
dict_values_rt_cond:
  %".21" = load i64, i64* %"dict_values_rt_i"
  %".22" = icmp slt i64 %".21", %".11"
  br i1 %".22", label %"dict_values_rt_body", label %"dict_values_rt_done"
dict_values_rt_body:
  %".24" = load i64, i64* %"dict_values_rt_i"
  %".25" = getelementptr [0 x {{i32, i8*}*, {i32, i8*}*}], [0 x {{i32, i8*}*, {i32, i8*}*}]* %".17", i32 0, i64 %".24"
  %".26" = getelementptr {{i32, i8*}*, {i32, i8*}*}, {{i32, i8*}*, {i32, i8*}*}* %".25", i32 0, i32 0
  %".27" = load {i32, i8*}*, {i32, i8*}** %".26"
  %".28" = getelementptr {{i32, i8*}*, {i32, i8*}*}, {{i32, i8*}*, {i32, i8*}*}* %".25", i32 0, i32 1
  %".29" = load {i32, i8*}*, {i32, i8*}** %".28"
  %".30" = icmp ne {i32, i8*}* %".27", null
  br i1 %".30", label %"dict_values_rt_live", label %"dict_values_rt_step"
dict_values_rt_done:
  ret {i32, i8*}* %".18"
dict_values_rt_live:
  %".32" = call {i32, i8*}* @"list_append"({i32, i8*}* %".18", {i32, i8*}* %".29")
  br label %"dict_values_rt_step"
dict_values_rt_step:
  %".34" = load i64, i64* %"dict_values_rt_i"
  %".35" = add i64 %".34", 1
  store i64 %".35", i64* %"dict_values_rt_i"
  br label %"dict_values_rt_cond"
}

@"str.values" = constant [7 x i8] c"values\00"
define void @"dict_update"({i32, i8*}* %".1", {i32, i8*}* %".2")
{
entry:
  %".4" = icmp eq {i32, i8*}* %".2", null
  br i1 %".4", label %"upd_not_iterable", label %"upd_have_src"
upd_have_src:
  %".6" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 0
  %".7" = load i32, i32* %".6"
  %".8" = icmp eq i32 %".7", 4
  %".9" = icmp eq i32 %".7", 9
  %".10" = or i1 %".8", %".9"
  %".11" = icmp eq i32 %".7", 8
  %".12" = or i1 %".10", %".11"
  %".13" = icmp eq i32 %".7", 5
  br i1 %".12", label %"upd_src_list", label %"upd_src_check"
upd_src_list:
  %".20" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 1
  %".21" = load i8*, i8** %".20"
  %".22" = bitcast i8* %".21" to {i64, i64, {i32, i8*}**}*
  %".23" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".22", i32 0, i32 0
  %".24" = load i64, i64* %".23"
  %".25" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".22", i32 0, i32 2
  %".26" = load {i32, i8*}**, {i32, i8*}*** %".25"
  %"upd_pair_i" = alloca i64
  store i64 0, i64* %"upd_pair_i"
  br label %"upd_pair_check"
upd_pair_check:
  %".29" = load i64, i64* %"upd_pair_i"
  %".30" = icmp slt i64 %".29", %".24"
  br i1 %".30", label %"upd_pair_body", label %"upd_pair_done"
upd_pair_body:
  %".32" = getelementptr {i32, i8*}*, {i32, i8*}** %".26", i64 %".29"
  %".33" = load {i32, i8*}*, {i32, i8*}** %".32"
  %".34" = icmp eq {i32, i8*}* %".33", null
  br i1 %".34", label %"upd_pair_bad", label %"upd_pair_have"
upd_pair_have:
  %".36" = getelementptr {i32, i8*}, {i32, i8*}* %".33", i32 0, i32 0
  %".37" = load i32, i32* %".36"
  %".38" = icmp eq i32 %".37", 4
  %".39" = icmp eq i32 %".37", 9
  %".40" = or i1 %".38", %".39"
  br i1 %".40", label %"upd_pair_is_seq", label %"upd_pair_str_chk"
upd_pair_str_chk:
  %".42" = icmp eq i32 %".37", 2
  br i1 %".42", label %"upd_pair_is_str", label %"upd_pair_bad"
upd_pair_is_seq:
  %".44" = getelementptr {i32, i8*}, {i32, i8*}* %".33", i32 0, i32 1
  %".45" = load i8*, i8** %".44"
  %".46" = bitcast i8* %".45" to {i64, i64, {i32, i8*}**}*
  %".47" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".46", i32 0, i32 0
  %".48" = load i64, i64* %".47"
  %".49" = icmp eq i64 %".48", 2
  br i1 %".49", label %"upd_pair_two", label %"upd_pair_len_bad"
upd_pair_is_str:
  %".59" = getelementptr {i32, i8*}, {i32, i8*}* %".33", i32 0, i32 1
  %".60" = load i8*, i8** %".59"
  %".61" = bitcast i8* %".60" to {i32, i8*}*
  %".62" = getelementptr {i32, i8*}, {i32, i8*}* %".61", i32 0, i32 0
  %".63" = load i32, i32* %".62"
  %".64" = sext i32 %".63" to i64
  %".65" = getelementptr {i32, i8*}, {i32, i8*}* %".61", i32 0, i32 1
  %".66" = load i8*, i8** %".65"
  %".67" = call {i8*, i64} @"pystr_cp_entry"(i8* %".66", i64 %".64")
  %".68" = extractvalue {i8*, i64} %".67", 0
  %".69" = bitcast i8* %".68" to i64*
  %".70" = extractvalue {i8*, i64} %".67", 1
  %".71" = icmp eq i64 %".70", 2
  br i1 %".71", label %"upd_pair_str_two", label %"upd_pair_len_bad"
upd_pair_two:
  %".51" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".46", i32 0, i32 2
  %".52" = load {i32, i8*}**, {i32, i8*}*** %".51"
  %".53" = getelementptr {i32, i8*}*, {i32, i8*}** %".52", i64 0
  %".54" = load {i32, i8*}*, {i32, i8*}** %".53"
  %".55" = getelementptr {i32, i8*}*, {i32, i8*}** %".52", i64 1
  %".56" = load {i32, i8*}*, {i32, i8*}** %".55"
  call void @"dict_set"({i32, i8*}* %".1", {i32, i8*}* %".54", {i32, i8*}* %".56")
  br label %"upd_pair_step"
upd_pair_str_two:
  %".73" = getelementptr i64, i64* %".69", i64 0
  %".74" = load i64, i64* %".73"
  %".75" = getelementptr i64, i64* %".69", i64 1
  %".76" = load i64, i64* %".75"
  %".77" = getelementptr i8, i8* %".66", i64 %".74"
  %".78" = sub i64 %".76", %".74"
  %".79" = trunc i64 %".78" to i32
  %".80" = call {i32, i8*}* @"create_str"(i8* %".77", i32 %".79")
  %".81" = getelementptr i8, i8* %".66", i64 %".76"
  %".82" = sub i64 %".64", %".76"
  %".83" = trunc i64 %".82" to i32
  %".84" = call {i32, i8*}* @"create_str"(i8* %".81", i32 %".83")
  call void @"dict_set"({i32, i8*}* %".1", {i32, i8*}* %".80", {i32, i8*}* %".84")
  br label %"upd_pair_step"
upd_pair_len_bad:
  %".87" = phi  i64 [%".48", %"upd_pair_is_seq"], [%".70", %"upd_pair_is_str"]
  %".88" = call i8* @"malloc"(i64 192)
  %".89" = getelementptr [84 x i8], [84 x i8]* @"str.ValueError_3a_20dictionary_20update_20sequence_20element_20_23_25lld_20has_20length_20_25lld_3b_202_20is_20required", i32 0, i32 0
  %".90" = call i32 (i8*, i64, i8*, ...) @"snprintf"(i8* %".88", i64 192, i8* %".89", i64 %".29", i64 %".87")
  call void @"silu_panic"(i8* %".88")
  unreachable
upd_pair_bad:
  %".93" = call i8* @"malloc"(i64 192)
  %".94" = getelementptr [81 x i8], [81 x i8]* @"str.TypeError_3a_20cannot_20convert_20dictionary_20update_20sequence_20element_20_23_25lld_20to_20a_20sequence", i32 0, i32 0
  %".95" = call i32 (i8*, i64, i8*, ...) @"snprintf"(i8* %".93", i64 192, i8* %".94", i64 %".29")
  call void @"silu_panic"(i8* %".93")
  unreachable
upd_pair_step:
  %".98" = add i64 %".29", 1
  store i64 %".98", i64* %"upd_pair_i"
  br label %"upd_pair_check"
upd_pair_done:
  ret void
upd_src_check:
  br i1 %".13", label %"upd_dict_src", label %"upd_src_str"
upd_src_str:
  %".102" = icmp eq i32 %".7", 2
  br i1 %".102", label %"upd_str_src", label %"upd_not_iterable"
upd_str_len_bad:
  %".116" = call i8* @"malloc"(i64 192)
  %".117" = getelementptr [84 x i8], [84 x i8]* @"str.ValueError_3a_20dictionary_20update_20sequence_20element_20_23_25lld_20has_20length_20_25lld_3b_202_20is_20required", i32 0, i32 0
  %".118" = call i32 (i8*, i64, i8*, ...) @"snprintf"(i8* %".116", i64 192, i8* %".117", i64 0, i64 1)
  call void @"silu_panic"(i8* %".116")
  unreachable
upd_dict_src:
  %".121" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 1
  %".122" = load i8*, i8** %".121"
  %".123" = bitcast i8* %".122" to {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}*
  %".124" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".123", i32 0, i32 0
  %".125" = load i64, i64* %".124"
  %".126" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".123", i32 0, i32 1
  %".127" = load i64, i64* %".126"
  %".128" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".123", i32 0, i32 2
  %".129" = load i64, i64* %".128"
  %".130" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".123", i32 0, i32 3
  %".131" = load i64*, i64** %".130"
  %".132" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".123", i32 0, i32 4
  %".133" = load [0 x {{i32, i8*}*, {i32, i8*}*}]*, [0 x {{i32, i8*}*, {i32, i8*}*}]** %".132"
  %"upd_i" = alloca i64
  store i64 0, i64* %"upd_i"
  br label %"upd_check"
upd_not_iterable:
  %".16" = getelementptr [39 x i8], [39 x i8]* @"str.TypeError_3a_20_27_25s_27_20object_20is_20not_20iterable", i32 0, i32 0
  %".17" = getelementptr [1 x i8], [1 x i8]* @"str.", i32 0, i32 0
  call void @"pyobj_panic_fmt"({i32, i8*}* %".2", i8* %".16", i8* %".17")
  unreachable
upd_check:
  %".136" = load i64, i64* %"upd_i"
  %".137" = icmp slt i64 %".136", %".127"
  br i1 %".137", label %"upd_body", label %"upd_done"
upd_body:
  %".139" = getelementptr [0 x {{i32, i8*}*, {i32, i8*}*}], [0 x {{i32, i8*}*, {i32, i8*}*}]* %".133", i32 0, i64 %".136"
  %".140" = getelementptr {{i32, i8*}*, {i32, i8*}*}, {{i32, i8*}*, {i32, i8*}*}* %".139", i32 0, i32 0
  %".141" = load {i32, i8*}*, {i32, i8*}** %".140"
  %".142" = icmp ne {i32, i8*}* %".141", null
  %".143" = getelementptr {{i32, i8*}*, {i32, i8*}*}, {{i32, i8*}*, {i32, i8*}*}* %".139", i32 0, i32 1
  %".144" = load {i32, i8*}*, {i32, i8*}** %".143"
  br i1 %".142", label %"upd_live", label %"upd_step"
upd_step:
  %".148" = add i64 %".136", 1
  store i64 %".148", i64* %"upd_i"
  br label %"upd_check"
upd_done:
  ret void
upd_str_src:
  %".104" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 1
  %".105" = load i8*, i8** %".104"
  %".106" = bitcast i8* %".105" to {i32, i8*}*
  %".107" = getelementptr {i32, i8*}, {i32, i8*}* %".106", i32 0, i32 0
  %".108" = load i32, i32* %".107"
  %".109" = sext i32 %".108" to i64
  %".110" = getelementptr {i32, i8*}, {i32, i8*}* %".106", i32 0, i32 1
  %".111" = load i8*, i8** %".110"
  %".112" = call {i8*, i64} @"pystr_cp_entry"(i8* %".111", i64 %".109")
  %".113" = extractvalue {i8*, i64} %".112", 1
  %".114" = icmp eq i64 %".113", 0
  br i1 %".114", label %"upd_done", label %"upd_str_len_bad"
upd_live:
  call void @"dict_set"({i32, i8*}* %".1", {i32, i8*}* %".141", {i32, i8*}* %".144")
  br label %"upd_step"
}

@"str.ValueError_3a_20dictionary_20update_20sequence_20element_20_23_25lld_20has_20length_20_25lld_3b_202_20is_20required" = constant [84 x i8] c"ValueError: dictionary update sequence element #%lld has length %lld; 2 is required\00"
@"str.TypeError_3a_20cannot_20convert_20dictionary_20update_20sequence_20element_20_23_25lld_20to_20a_20sequence" = constant [81 x i8] c"TypeError: cannot convert dictionary update sequence element #%lld to a sequence\00"
define {i32, i8*}* @"pyobj_update_dispatch"({i32, i8*}* %".1", {i32, i8*}* %".2", i64 %".3")
{
entry:
  %".5" = getelementptr [7 x i8], [7 x i8]* @"str.update", i32 0, i32 0
  call void @"pyobj_require_tag"({i32, i8*}* %".1", i64 288, i8* %".5")
  %".7" = icmp eq i64 %".3", 0
  br i1 %".7", label %"ud_noop", label %"ud_have_src"
ud_set:
  %".18" = icmp ne {i32, i8*}* %".2", null
  br i1 %".18", label %"ud_src_tag", label %"ud_not_iterable"
ud_dict:
  call void @"dict_update"({i32, i8*}* %".1", {i32, i8*}* %".2")
  ret {i32, i8*}* %".1"
ud_noop:
  ret {i32, i8*}* %".1"
ud_have_src:
  %".10" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 0
  %".11" = load i32, i32* %".10"
  %".12" = icmp eq i32 %".11", 4
  %".13" = icmp eq i32 %".11", 8
  %".14" = or i1 %".12", %".13"
  br i1 %".14", label %"ud_set", label %"ud_dict"
ud_src_tag:
  %".20" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 0
  %".21" = load i32, i32* %".20"
  %".22" = icmp eq i32 %".21", 2
  %".23" = icmp eq i32 %".21", 4
  %".24" = or i1 %".22", %".23"
  %".25" = icmp eq i32 %".21", 5
  %".26" = icmp eq i32 %".21", 8
  %".27" = or i1 %".25", %".26"
  %".28" = or i1 %".24", %".27"
  %".29" = icmp eq i32 %".21", 9
  %".30" = or i1 %".28", %".29"
  br i1 %".30", label %"ud_iter", label %"ud_not_iterable"
ud_iter:
  %".36" = call {i32, i8*}* @"pyobj_iter_keys"({i32, i8*}* %".2")
  %".37" = call i64 @"list_length"({i32, i8*}* %".36")
  %"ud_i" = alloca i64
  store i64 0, i64* %"ud_i"
  br label %"ud_cond"
ud_not_iterable:
  %".32" = getelementptr [39 x i8], [39 x i8]* @"str.TypeError_3a_20_27_25s_27_20object_20is_20not_20iterable", i32 0, i32 0
  %".33" = getelementptr [1 x i8], [1 x i8]* @"str.", i32 0, i32 0
  call void @"pyobj_panic_fmt"({i32, i8*}* %".2", i8* %".32", i8* %".33")
  unreachable
ud_cond:
  %".40" = load i64, i64* %"ud_i"
  %".41" = icmp slt i64 %".40", %".37"
  br i1 %".41", label %"ud_body", label %"ud_done"
ud_body:
  %".43" = load i64, i64* %"ud_i"
  %".44" = call {i32, i8*}* @"create_int"(i64 %".43")
  %".45" = call {i32, i8*}* @"list_get"({i32, i8*}* %".36", {i32, i8*}* %".44")
  %".46" = call {i32, i8*}* @"pyobj_set_add"({i32, i8*}* %".1", {i32, i8*}* %".45")
  %".47" = load i64, i64* %"ud_i"
  %".48" = add i64 %".47", 1
  store i64 %".48", i64* %"ud_i"
  br label %"ud_cond"
ud_done:
  ret {i32, i8*}* %".1"
}

@"str.update" = constant [7 x i8] c"update\00"
define {i32, i8*}* @"pyobj_str_char_at"({i32, i8*}* %".1", {i32, i8*}* %".2")
{
entry:
  %".4" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 1
  %".5" = load i8*, i8** %".4"
  %".6" = bitcast i8* %".5" to i64*
  %".7" = load i64, i64* %".6"
  %".8" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".9" = load i8*, i8** %".8"
  %".10" = bitcast i8* %".9" to {i32, i8*}*
  %".11" = getelementptr {i32, i8*}, {i32, i8*}* %".10", i32 0, i32 0
  %".12" = load i32, i32* %".11"
  %".13" = sext i32 %".12" to i64
  %".14" = getelementptr {i32, i8*}, {i32, i8*}* %".10", i32 0, i32 1
  %".15" = load i8*, i8** %".14"
  %".16" = call {i8*, i64} @"pystr_cp_entry"(i8* %".15", i64 %".13")
  %".17" = extractvalue {i8*, i64} %".16", 1
  %".18" = extractvalue {i8*, i64} %".16", 0
  %".19" = icmp slt i64 %".7", 0
  %".20" = add i64 %".7", %".17"
  %".21" = select  i1 %".19", i64 %".20", i64 %".7"
  %".22" = icmp sge i64 %".21", 0
  %".23" = icmp slt i64 %".21", %".17"
  %".24" = and i1 %".22", %".23"
  br i1 %".24", label %"ok", label %"index_error"
ok:
  %".29" = bitcast i8* %".18" to i64*
  %".30" = getelementptr i64, i64* %".29", i64 %".21"
  %".31" = load i64, i64* %".30"
  %".32" = getelementptr i8, i8* %".15", i64 %".31"
  %".33" = load i8, i8* %".32"
  %".34" = and i8 %".33", 224
  %".35" = icmp eq i8 %".34", 192
  %".36" = and i8 %".33", 240
  %".37" = icmp eq i8 %".36", 224
  %".38" = and i8 %".33", 248
  %".39" = icmp eq i8 %".38", 240
  %".40" = select  i1 %".35", i64 2, i64 1
  %".41" = select  i1 %".37", i64 3, i64 %".40"
  %".42" = select  i1 %".39", i64 4, i64 %".41"
  %".43" = call i8* @"malloc"(i64 %".42")
  %".44" = getelementptr i8, i8* %".15", i64 %".31"
  call void @"llvm.memcpy.p0i8.p0i8.i64"(i8* %".43", i8* %".44", i64 %".42", i1 0)
  %".46" = trunc i64 %".42" to i32
  %".47" = call {i32, i8*}* @"create_str"(i8* %".43", i32 %".46")
  ret {i32, i8*}* %".47"
index_error:
  %".26" = getelementptr [38 x i8], [38 x i8]* @"str.IndexError_3a_20string_20index_20out_20of_20range", i32 0, i32 0
  call void @"silu_panic"(i8* %".26")
  unreachable
}

@"str.IndexError_3a_20string_20index_20out_20of_20range" = constant [38 x i8] c"IndexError: string index out of range\00"
define {i32, i8*}* @"pyobj_str_slice"({i32, i8*}* %".1", i64 %".2", i64 %".3", i64 %".4", i1 %".5", i1 %".6")
{
entry:
  %".8" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 0
  %".9" = load i32, i32* %".8"
  %".10" = icmp ne i32 %".9", 2
  br i1 %".10", label %"tag_error", label %"str_case"
step_ok:
  %".32" = icmp slt i64 %".4", 0
  %".33" = sub i64 %".24", 1
  %".34" = select  i1 %".32", i64 %".33", i64 0
  %".35" = select  i1 %".32", i64 %".33", i64 %".24"
  %".36" = icmp slt i64 %".2", 0
  %".37" = add i64 %".2", %".24"
  %".38" = select  i1 %".36", i64 %".37", i64 %".2"
  %".39" = select  i1 %".5", i64 %".38", i64 %".34"
  %".40" = icmp slt i64 %".39", 0
  %".41" = select  i1 %".40", i64 0, i64 %".39"
  %".42" = icmp sgt i64 %".41", %".35"
  %".43" = select  i1 %".42", i64 %".35", i64 %".41"
  %".44" = select  i1 %".32", i64 -1, i64 %".24"
  %".45" = select  i1 %".32", i64 -1, i64 0
  %".46" = select  i1 %".32", i64 %".33", i64 %".24"
  %".47" = icmp slt i64 %".3", 0
  %".48" = add i64 %".3", %".24"
  %".49" = select  i1 %".47", i64 %".48", i64 %".3"
  %".50" = select  i1 %".6", i64 %".49", i64 %".44"
  %".51" = icmp slt i64 %".50", %".45"
  %".52" = select  i1 %".51", i64 %".45", i64 %".50"
  %".53" = icmp sgt i64 %".52", %".46"
  %".54" = select  i1 %".53", i64 %".46", i64 %".52"
  %".55" = sub i64 %".54", %".43"
  %".56" = sub i64 %".55", 1
  %".57" = sdiv i64 %".56", %".4"
  %".58" = icmp sgt i64 %".55", 0
  %".59" = add i64 %".57", 1
  %".60" = select  i1 %".58", i64 %".59", i64 0
  %".61" = sub i64 0, %".4"
  %".62" = sub i64 %".43", %".54"
  %".63" = sub i64 %".62", 1
  %".64" = sdiv i64 %".63", %".61"
  %".65" = icmp sgt i64 %".62", 0
  %".66" = add i64 %".64", 1
  %".67" = select  i1 %".65", i64 %".66", i64 0
  %".68" = select  i1 %".32", i64 %".67", i64 %".60"
  %".69" = icmp sgt i64 %".68", 0
  %".70" = select  i1 %".69", i64 %".20", i64 1
  %".71" = call i8* @"malloc"(i64 %".70")
  %"slice_i" = alloca i64
  %"slice_out" = alloca i64
  store i64 0, i64* %"slice_i"
  store i64 0, i64* %"slice_out"
  br label %"copy_cond"
zero_step:
  %".29" = getelementptr [38 x i8], [38 x i8]* @"str.ValueError_3a_20slice_20step_20cannot_20be_20zero", i32 0, i32 0
  call void @"silu_panic"(i8* %".29")
  unreachable
copy_cond:
  %".75" = load i64, i64* %"slice_i"
  %".76" = icmp slt i64 %".75", %".68"
  br i1 %".76", label %"copy_body", label %"copy_done"
copy_body:
  %".78" = mul i64 %".75", %".4"
  %".79" = add i64 %".43", %".78"
  %".80" = getelementptr i64, i64* %".26", i64 %".79"
  %".81" = load i64, i64* %".80"
  %".82" = getelementptr i8, i8* %".22", i64 %".81"
  %".83" = load i8, i8* %".82"
  %".84" = and i8 %".83", 224
  %".85" = icmp eq i8 %".84", 192
  %".86" = and i8 %".83", 240
  %".87" = icmp eq i8 %".86", 224
  %".88" = and i8 %".83", 248
  %".89" = icmp eq i8 %".88", 240
  %".90" = select  i1 %".85", i64 2, i64 1
  %".91" = select  i1 %".87", i64 3, i64 %".90"
  %".92" = select  i1 %".89", i64 4, i64 %".91"
  %".93" = load i64, i64* %"slice_out"
  %".94" = getelementptr i8, i8* %".71", i64 %".93"
  %".95" = getelementptr i8, i8* %".22", i64 %".81"
  call void @"llvm.memcpy.p0i8.p0i8.i64"(i8* %".94", i8* %".95", i64 %".92", i1 0)
  %".97" = add i64 %".93", %".92"
  store i64 %".97", i64* %"slice_out"
  %".99" = add i64 %".75", 1
  store i64 %".99", i64* %"slice_i"
  br label %"copy_cond"
copy_done:
  %".102" = load i64, i64* %"slice_out"
  %".103" = trunc i64 %".102" to i32
  %".104" = call {i32, i8*}* @"create_str"(i8* %".71", i32 %".103")
  ret {i32, i8*}* %".104"
tag_error:
  %".12" = getelementptr [41 x i8], [41 x i8]* @"str.TypeError_3a_20only_20str_20slicing_20is_20supported", i32 0, i32 0
  call void @"silu_panic"(i8* %".12")
  unreachable
str_case:
  %".15" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".16" = load i8*, i8** %".15"
  %".17" = bitcast i8* %".16" to {i32, i8*}*
  %".18" = getelementptr {i32, i8*}, {i32, i8*}* %".17", i32 0, i32 0
  %".19" = load i32, i32* %".18"
  %".20" = sext i32 %".19" to i64
  %".21" = getelementptr {i32, i8*}, {i32, i8*}* %".17", i32 0, i32 1
  %".22" = load i8*, i8** %".21"
  %".23" = call {i8*, i64} @"pystr_cp_entry"(i8* %".22", i64 %".20")
  %".24" = extractvalue {i8*, i64} %".23", 1
  %".25" = extractvalue {i8*, i64} %".23", 0
  %".26" = bitcast i8* %".25" to i64*
  %".27" = icmp eq i64 %".4", 0
  br i1 %".27", label %"zero_step", label %"step_ok"
}

@"str.TypeError_3a_20only_20str_20slicing_20is_20supported" = constant [41 x i8] c"TypeError: only str slicing is supported\00"
@"str.ValueError_3a_20slice_20step_20cannot_20be_20zero" = constant [38 x i8] c"ValueError: slice step cannot be zero\00"
define {i32, i8*}* @"pyobj_list_slice"({i32, i8*}* %".1", i64 %".2", i64 %".3", i64 %".4", i1 %".5", i1 %".6")
{
entry:
  %".8" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 0
  %".9" = load i32, i32* %".8"
  %".10" = icmp ne i32 %".9", 4
  %".11" = icmp ne i32 %".9", 9
  %".12" = and i1 %".10", %".11"
  br i1 %".12", label %"ls_tag_error", label %"lst_case"
lst_case:
  %".17" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".18" = load i8*, i8** %".17"
  %".19" = bitcast i8* %".18" to {i64, i64, {i32, i8*}**}*
  %".20" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".19", i32 0, i32 0
  %".21" = load i64, i64* %".20"
  %".22" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".19", i32 0, i32 2
  %".23" = load {i32, i8*}**, {i32, i8*}*** %".22"
  %".24" = icmp eq i64 %".4", 0
  br i1 %".24", label %"ls_zero_step", label %"ls_step_ok"
ls_zero_step:
  %".26" = getelementptr [38 x i8], [38 x i8]* @"str.ValueError_3a_20slice_20step_20cannot_20be_20zero", i32 0, i32 0
  call void @"silu_panic"(i8* %".26")
  unreachable
ls_step_ok:
  %".29" = icmp slt i64 %".4", 0
  %".30" = sub i64 %".21", 1
  %".31" = select  i1 %".29", i64 %".30", i64 0
  %".32" = select  i1 %".29", i64 %".30", i64 %".21"
  %".33" = icmp slt i64 %".2", 0
  %".34" = add i64 %".2", %".21"
  %".35" = select  i1 %".33", i64 %".34", i64 %".2"
  %".36" = select  i1 %".5", i64 %".35", i64 %".31"
  %".37" = icmp slt i64 %".36", 0
  %".38" = select  i1 %".37", i64 0, i64 %".36"
  %".39" = icmp sgt i64 %".38", %".32"
  %".40" = select  i1 %".39", i64 %".32", i64 %".38"
  %".41" = select  i1 %".29", i64 -1, i64 %".21"
  %".42" = select  i1 %".29", i64 -1, i64 0
  %".43" = select  i1 %".29", i64 %".30", i64 %".21"
  %".44" = icmp slt i64 %".3", 0
  %".45" = add i64 %".3", %".21"
  %".46" = select  i1 %".44", i64 %".45", i64 %".3"
  %".47" = select  i1 %".6", i64 %".46", i64 %".41"
  %".48" = icmp slt i64 %".47", %".42"
  %".49" = select  i1 %".48", i64 %".42", i64 %".47"
  %".50" = icmp sgt i64 %".49", %".43"
  %".51" = select  i1 %".50", i64 %".43", i64 %".49"
  %".52" = sub i64 %".51", %".40"
  %".53" = sub i64 %".52", 1
  %".54" = sdiv i64 %".53", %".4"
  %".55" = icmp sgt i64 %".52", 0
  %".56" = add i64 %".54", 1
  %".57" = select  i1 %".55", i64 %".56", i64 0
  %".58" = sub i64 0, %".4"
  %".59" = sub i64 %".40", %".51"
  %".60" = sub i64 %".59", 1
  %".61" = sdiv i64 %".60", %".58"
  %".62" = icmp sgt i64 %".59", 0
  %".63" = add i64 %".61", 1
  %".64" = select  i1 %".62", i64 %".63", i64 0
  %".65" = select  i1 %".29", i64 %".64", i64 %".57"
  %".66" = call {i32, i8*}* @"create_list"()
  %"ls_i" = alloca i64
  store i64 0, i64* %"ls_i"
  br label %"ls_cond"
ls_cond:
  %".69" = load i64, i64* %"ls_i"
  %".70" = icmp slt i64 %".69", %".65"
  br i1 %".70", label %"ls_body", label %"ls_done"
ls_body:
  %".72" = mul i64 %".69", %".4"
  %".73" = add i64 %".40", %".72"
  %".74" = mul i64 %".69", %".58"
  %".75" = sub i64 %".40", %".74"
  %".76" = select  i1 %".29", i64 %".75", i64 %".73"
  %".77" = getelementptr {i32, i8*}*, {i32, i8*}** %".23", i64 %".76"
  %".78" = load {i32, i8*}*, {i32, i8*}** %".77"
  %".79" = call {i32, i8*}* @"list_append"({i32, i8*}* %".66", {i32, i8*}* %".78")
  %".80" = add i64 %".69", 1
  store i64 %".80", i64* %"ls_i"
  br label %"ls_cond"
ls_done:
  ret {i32, i8*}* %".66"
ls_tag_error:
  %".14" = getelementptr [42 x i8], [42 x i8]* @"str.TypeError_3a_20only_20list_20slicing_20is_20supported", i32 0, i32 0
  call void @"silu_panic"(i8* %".14")
  unreachable
}

@"str.TypeError_3a_20only_20list_20slicing_20is_20supported" = constant [42 x i8] c"TypeError: only list slicing is supported\00"
define {i32, i8*}* @"pyobj_slice_any"({i32, i8*}* %".1", i64 %".2", i64 %".3", i64 %".4", i1 %".5", i1 %".6")
{
entry:
  %".8" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 0
  %".9" = load i32, i32* %".8"
  %".10" = icmp eq i32 %".9", 2
  br i1 %".10", label %"sa_str", label %"sa_lst_chk"
sa_str:
  %".12" = call {i32, i8*}* @"pyobj_str_slice"({i32, i8*}* %".1", i64 %".2", i64 %".3", i64 %".4", i1 %".5", i1 %".6")
  ret {i32, i8*}* %".12"
sa_lst_chk:
  %".14" = icmp eq i32 %".9", 4
  %".15" = icmp eq i32 %".9", 9
  %".16" = or i1 %".14", %".15"
  br i1 %".16", label %"sa_do_list", label %"sa_error"
sa_do_list:
  %".18" = call {i32, i8*}* @"pyobj_list_slice"({i32, i8*}* %".1", i64 %".2", i64 %".3", i64 %".4", i1 %".5", i1 %".6")
  %".19" = getelementptr {i32, i8*}, {i32, i8*}* %".18", i32 0, i32 0
  %".20" = icmp eq i32 %".9", 9
  %".21" = select  i1 %".20", i32 9, i32 4
  store i32 %".21", i32* %".19"
  ret {i32, i8*}* %".18"
sa_error:
  %".24" = getelementptr [35 x i8], [35 x i8]* @"str.TypeError_3a_20object_20is_20not_20sliceable", i32 0, i32 0
  call void @"silu_panic"(i8* %".24")
  unreachable
}

@"str.TypeError_3a_20object_20is_20not_20sliceable" = constant [35 x i8] c"TypeError: object is not sliceable\00"
define void @"pyobj_subscript_key"({i32, i8*}* %".1", i8* %".2")
{
entry:
  %".4" = icmp ne {i32, i8*}* %".1", null
  br i1 %".4", label %"sk_have", label %"sk_bad"
sk_have:
  %".6" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 0
  %".7" = load i32, i32* %".6"
  %".8" = icmp eq i32 %".7", 0
  %".9" = icmp eq i32 %".7", 3
  %".10" = or i1 %".8", %".9"
  br i1 %".10", label %"sk_ok", label %"sk_bad"
sk_bad:
  %".12" = getelementptr [1 x i8], [1 x i8]* @"str.", i32 0, i32 0
  call void @"pyobj_panic_fmt"({i32, i8*}* %".1", i8* %".2", i8* %".12")
  unreachable
sk_ok:
  ret void
}

define {i32, i8*}* @"pyobj_subscript"({i32, i8*}* %".1", {i32, i8*}* %".2")
{
entry:
  %".4" = getelementptr [44 x i8], [44 x i8]* @"str.TypeError_3a_20_27_25s_27_20object_20is_20not_20subscriptable", i32 0, i32 0
  %".5" = icmp ne {i32, i8*}* %".1", null
  br i1 %".5", label %"sub_have", label %"sub_null"
sub_list:
  %".22" = icmp eq i32 %".11", 9
  %".23" = getelementptr [60 x i8], [60 x i8]* @"str.TypeError_3a_20tuple_20indices_20must_20be_20integers_20or_20slices_2c_20not_20_25s", i32 0, i32 0
  %".24" = getelementptr [59 x i8], [59 x i8]* @"str.TypeError_3a_20list_20indices_20must_20be_20integers_20or_20slices_2c_20not_20_25s", i32 0, i32 0
  %".25" = select  i1 %".22", i8* %".23", i8* %".24"
  call void @"pyobj_subscript_key"({i32, i8*}* %".2", i8* %".25")
  %".27" = call {i32, i8*}* @"list_get"({i32, i8*}* %".1", {i32, i8*}* %".2")
  ret {i32, i8*}* %".27"
sub_str_check:
  %".16" = icmp eq i32 %".11", 2
  br i1 %".16", label %"sub_str_do", label %"sub_dict_check"
sub_str_do:
  %".18" = getelementptr [53 x i8], [53 x i8]* @"str.TypeError_3a_20string_20indices_20must_20be_20integers_2c_20not_20_27_25s_27", i32 0, i32 0
  call void @"pyobj_subscript_key"({i32, i8*}* %".2", i8* %".18")
  %".20" = call {i32, i8*}* @"pyobj_str_char_at"({i32, i8*}* %".1", {i32, i8*}* %".2")
  ret {i32, i8*}* %".20"
sub_dict_check:
  %".29" = icmp eq i32 %".11", 5
  br i1 %".29", label %"sub_dict_do", label %"sub_error"
sub_dict_do:
  %"sub_slot" = alloca i64
  %".31" = call i64 @"dict_find_probe"({i32, i8*}* %".1", {i32, i8*}* %".2", i64* %"sub_slot")
  %".32" = icmp sge i64 %".31", 0
  br i1 %".32", label %"sub_dict_hit", label %"sub_key_error"
sub_error:
  %".54" = getelementptr [39 x i8], [39 x i8]* @"str.TypeError_3a_20object_20is_20not_20subscriptable", i32 0, i32 0
  call void @"silu_panic"(i8* %".54")
  unreachable
sub_null:
  %".7" = getelementptr [1 x i8], [1 x i8]* @"str.", i32 0, i32 0
  call void @"pyobj_panic_fmt"({i32, i8*}* %".1", i8* %".4", i8* %".7")
  unreachable
sub_have:
  %".10" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 0
  %".11" = load i32, i32* %".10"
  %".12" = icmp eq i32 %".11", 4
  %".13" = icmp eq i32 %".11", 9
  %".14" = or i1 %".12", %".13"
  br i1 %".14", label %"sub_list", label %"sub_str_check"
sub_dict_hit:
  %".34" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".35" = load i8*, i8** %".34"
  %".36" = bitcast i8* %".35" to {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}*
  %".37" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".36", i32 0, i32 0
  %".38" = load i64, i64* %".37"
  %".39" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".36", i32 0, i32 1
  %".40" = load i64, i64* %".39"
  %".41" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".36", i32 0, i32 2
  %".42" = load i64, i64* %".41"
  %".43" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".36", i32 0, i32 3
  %".44" = load i64*, i64** %".43"
  %".45" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".36", i32 0, i32 4
  %".46" = load [0 x {{i32, i8*}*, {i32, i8*}*}]*, [0 x {{i32, i8*}*, {i32, i8*}*}]** %".45"
  %".47" = getelementptr [0 x {{i32, i8*}*, {i32, i8*}*}], [0 x {{i32, i8*}*, {i32, i8*}*}]* %".46", i32 0, i64 %".31"
  %".48" = getelementptr {{i32, i8*}*, {i32, i8*}*}, {{i32, i8*}*, {i32, i8*}*}* %".47", i32 0, i32 1
  %".49" = load {i32, i8*}*, {i32, i8*}** %".48"
  ret {i32, i8*}* %".49"
sub_key_error:
  %".51" = getelementptr [24 x i8], [24 x i8]* @"str.KeyError_3a_20key_20not_20found", i32 0, i32 0
  call void @"silu_panic"(i8* %".51")
  unreachable
}

@"str.TypeError_3a_20_27_25s_27_20object_20is_20not_20subscriptable" = constant [44 x i8] c"TypeError: '%s' object is not subscriptable\00"
@"str.TypeError_3a_20string_20indices_20must_20be_20integers_2c_20not_20_27_25s_27" = constant [53 x i8] c"TypeError: string indices must be integers, not '%s'\00"
@"str.TypeError_3a_20tuple_20indices_20must_20be_20integers_20or_20slices_2c_20not_20_25s" = constant [60 x i8] c"TypeError: tuple indices must be integers or slices, not %s\00"
@"str.TypeError_3a_20list_20indices_20must_20be_20integers_20or_20slices_2c_20not_20_25s" = constant [59 x i8] c"TypeError: list indices must be integers or slices, not %s\00"
@"str.TypeError_3a_20object_20is_20not_20subscriptable" = constant [39 x i8] c"TypeError: object is not subscriptable\00"
define void @"pyobj_subscript_set"({i32, i8*}* %".1", {i32, i8*}* %".2", {i32, i8*}* %".3")
{
entry:
  %".5" = getelementptr [56 x i8], [56 x i8]* @"str.TypeError_3a_20_27_25s_27_20object_20does_20not_20support_20item_20assignment", i32 0, i32 0
  %".6" = icmp ne {i32, i8*}* %".1", null
  br i1 %".6", label %"sub_have", label %"sub_null"
sub_list:
  %".15" = getelementptr [59 x i8], [59 x i8]* @"str.TypeError_3a_20list_20indices_20must_20be_20integers_20or_20slices_2c_20not_20_25s", i32 0, i32 0
  call void @"pyobj_subscript_key"({i32, i8*}* %".2", i8* %".15")
  call void @"list_set"({i32, i8*}* %".1", {i32, i8*}* %".2", {i32, i8*}* %".3")
  ret void
sub_dict_check:
  %".19" = icmp eq i32 %".12", 5
  br i1 %".19", label %"sub_dict_do", label %"sub_error"
sub_dict_do:
  call void @"dict_set"({i32, i8*}* %".1", {i32, i8*}* %".2", {i32, i8*}* %".3")
  ret void
sub_error:
  %".23" = getelementptr [56 x i8], [56 x i8]* @"str.TypeError_3a_20_27_25s_27_20object_20does_20not_20support_20item_20assignment", i32 0, i32 0
  %".24" = getelementptr [1 x i8], [1 x i8]* @"str.", i32 0, i32 0
  call void @"pyobj_panic_fmt"({i32, i8*}* %".1", i8* %".23", i8* %".24")
  unreachable
sub_null:
  %".8" = getelementptr [1 x i8], [1 x i8]* @"str.", i32 0, i32 0
  call void @"pyobj_panic_fmt"({i32, i8*}* %".1", i8* %".5", i8* %".8")
  unreachable
sub_have:
  %".11" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 0
  %".12" = load i32, i32* %".11"
  %".13" = icmp eq i32 %".12", 4
  br i1 %".13", label %"sub_list", label %"sub_dict_check"
}

@"str.TypeError_3a_20_27_25s_27_20object_20does_20not_20support_20item_20assignment" = constant [56 x i8] c"TypeError: '%s' object does not support item assignment\00"
define void @"pyobj_clear"({i32, i8*}* %".1")
{
entry:
  %".3" = getelementptr [6 x i8], [6 x i8]* @"str.clear", i32 0, i32 0
  call void @"pyobj_require_tag"({i32, i8*}* %".1", i64 48, i8* %".3")
  %".5" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 0
  %".6" = load i32, i32* %".5"
  %".7" = icmp eq i32 %".6", 4
  br i1 %".7", label %"clear_list", label %"clear_dict_check"
clear_list:
  call void @"list_clear"({i32, i8*}* %".1")
  ret void
clear_dict_check:
  %".11" = icmp eq i32 %".6", 5
  br i1 %".11", label %"clear_dict", label %"clear_error"
clear_dict:
  call void @"dict_clear_entries"({i32, i8*}* %".1")
  ret void
clear_error:
  %".15" = getelementptr [38 x i8], [38 x i8]* @"str.AttributeError_3a_20object_20has_20no_20clear_28_29", i32 0, i32 0
  call void @"silu_panic"(i8* %".15")
  unreachable
}

@"str.AttributeError_3a_20object_20has_20no_20clear_28_29" = constant [38 x i8] c"AttributeError: object has no clear()\00"
declare double @"llvm.sqrt.f64"(double %".1")

declare double @"pow"(double %".1", double %".2")

define double @"float_pow_checked"(double %".1", double %".2")
{
entry:
  %".4" = fcmp oeq double %".1",              0x0
  %".5" = fcmp olt double %".2",              0x0
  %".6" = and i1 %".4", %".5"
  br i1 %".6", label %"zdiv", label %"do_pow"
zdiv:
  %".8" = getelementptr [60 x i8], [60 x i8]* @"str.ZeroDivisionError_3a_200.0_20cannot_20be_20raised_20to_20a_20negative_20power", i32 0, i32 0
  call void @"silu_panic"(i8* %".8")
  unreachable
do_pow:
  %".11" = call double @"pow"(double %".1", double %".2")
  %".12" = bitcast double %".1" to i64
  %".13" = and i64 %".12", 9223372036854775807
  %".14" = bitcast double %".2" to i64
  %".15" = and i64 %".14", 9223372036854775807
  %".16" = icmp ult i64 %".13", 9218868437227405312
  %".17" = icmp ult i64 %".15", 9218868437227405312
  %".18" = and i1 %".16", %".17"
  br i1 %".18", label %"chk_res", label %"done"
chk_res:
  %".20" = bitcast double %".11" to i64
  %".21" = and i64 %".20", 9223372036854775807
  %".22" = icmp eq i64 %".21", 9218868437227405312
  br i1 %".22", label %"ovf", label %"chk_nan"
ovf:
  %".24" = call i8* @"strerror"(i32 34)
  %".25" = call i8* @"malloc"(i64 192)
  %".26" = getelementptr [26 x i8], [26 x i8]* @"str.OverflowError_3a_20_2834_2c_20_27_25s_27_29", i32 0, i32 0
  %".27" = call i32 (i8*, i64, i8*, ...) @"snprintf"(i8* %".25", i64 192, i8* %".26", i8* %".24")
  call void @"silu_panic"(i8* %".25")
  unreachable
chk_nan:
  %".30" = fcmp uno double %".11", %".11"
  br i1 %".30", label %"cplx", label %"done"
cplx:
  %".32" = getelementptr [67 x i8], [67 x i8]* @"str.ValueError_3a_20negative_20number_20cannot_20be_20raised_20to_20a_20fractional_20power", i32 0, i32 0
  call void @"silu_panic"(i8* %".32")
  unreachable
done:
  ret double %".11"
}

@"str.ZeroDivisionError_3a_200.0_20cannot_20be_20raised_20to_20a_20negative_20power" = constant [60 x i8] c"ZeroDivisionError: 0.0 cannot be raised to a negative power\00"
declare i8* @"strerror"(i32 %".1")

@"str.OverflowError_3a_20_2834_2c_20_27_25s_27_29" = constant [26 x i8] c"OverflowError: (34, '%s')\00"
@"str.ValueError_3a_20negative_20number_20cannot_20be_20raised_20to_20a_20fractional_20power" = constant [67 x i8] c"ValueError: negative number cannot be raised to a fractional power\00"
define i64 @"int_pow_checked"(i64 %".1", i64 %".2")
{
entry:
  %"pow_base" = alloca i64
  %"pow_exp" = alloca i64
  %"pow_res" = alloca i64
  store i64 %".1", i64* %"pow_base"
  store i64 %".2", i64* %"pow_exp"
  store i64 1, i64* %"pow_res"
  br label %"pow_loop"
pow_loop:
  %".8" = load i64, i64* %"pow_exp"
  %".9" = icmp sgt i64 %".8", 0
  br i1 %".9", label %"pow_body", label %"pow_end"
pow_body:
  %".11" = load i64, i64* %"pow_exp"
  %".12" = and i64 %".11", 1
  %".13" = icmp eq i64 %".12", 1
  br i1 %".13", label %"pow_odd", label %"pow_shift"
pow_odd:
  %".15" = load i64, i64* %"pow_res"
  %".16" = load i64, i64* %"pow_base"
  %".17" = call {i64, i1} @"llvm.smul.with.overflow.i64"(i64 %".15", i64 %".16")
  %".18" = extractvalue {i64, i1} %".17", 0
  %".19" = extractvalue {i64, i1} %".17", 1
  br i1 %".19", label %"panic_bad", label %"panic_ok"
pow_shift:
  %".26" = load i64, i64* %"pow_exp"
  %".27" = ashr i64 %".26", 1
  store i64 %".27", i64* %"pow_exp"
  %".29" = icmp sgt i64 %".27", 0
  br i1 %".29", label %"pow_square", label %"pow_loop"
pow_square:
  %".31" = load i64, i64* %"pow_base"
  %".32" = load i64, i64* %"pow_base"
  %".33" = call {i64, i1} @"llvm.smul.with.overflow.i64"(i64 %".31", i64 %".32")
  %".34" = extractvalue {i64, i1} %".33", 0
  %".35" = extractvalue {i64, i1} %".33", 1
  br i1 %".35", label %"panic_bad.1", label %"panic_ok.1"
pow_end:
  %".42" = load i64, i64* %"pow_res"
  ret i64 %".42"
panic_bad:
  %".21" = getelementptr [39 x i8], [39 x i8]* @"str.OverflowError_3a_20integer_20overflow_20in_20mul", i32 0, i32 0
  call void @"silu_panic"(i8* %".21")
  unreachable
panic_ok:
  store i64 %".18", i64* %"pow_res"
  br label %"pow_shift"
panic_bad.1:
  %".37" = getelementptr [39 x i8], [39 x i8]* @"str.OverflowError_3a_20integer_20overflow_20in_20mul", i32 0, i32 0
  call void @"silu_panic"(i8* %".37")
  unreachable
panic_ok.1:
  store i64 %".34", i64* %"pow_base"
  br label %"pow_loop"
}

define i64 @"unbox_int"({i32, i8*}* %".1")
{
entry:
  %".3" = icmp eq {i32, i8*}* %".1", null
  br i1 %".3", label %"unbox_bad", label %"unbox_ok"
unbox_ok:
  %".5" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 0
  %".6" = load i32, i32* %".5"
  %".7" = icmp eq i32 %".6", 0
  %".8" = icmp eq i32 %".6", 3
  %".9" = or i1 %".7", %".8"
  br i1 %".9", label %"unbox_load", label %"unbox_bad"
unbox_load:
  %".11" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".12" = load i8*, i8** %".11"
  %".13" = bitcast i8* %".12" to i64*
  %".14" = load i64, i64* %".13"
  ret i64 %".14"
unbox_bad:
  %".16" = getelementptr [33 x i8], [33 x i8]* @"str.TypeError_3a_20expected_20an_20int_20value", i32 0, i32 0
  call void @"silu_panic"(i8* %".16")
  unreachable
}

@"str.TypeError_3a_20expected_20an_20int_20value" = constant [33 x i8] c"TypeError: expected an int value\00"
define double @"unbox_float"({i32, i8*}* %".1")
{
entry:
  %".3" = icmp eq {i32, i8*}* %".1", null
  br i1 %".3", label %"unbox_bad", label %"unbox_ok"
unbox_ok:
  %".5" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 0
  %".6" = load i32, i32* %".5"
  %".7" = icmp eq i32 %".6", 1
  br i1 %".7", label %"unbox_f64", label %"unbox_int_chk"
unbox_f64:
  %".9" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".10" = load i8*, i8** %".9"
  %".11" = bitcast i8* %".10" to double*
  %".12" = load double, double* %".11"
  ret double %".12"
unbox_int_chk:
  %".14" = icmp eq i32 %".6", 0
  %".15" = icmp eq i32 %".6", 3
  %".16" = or i1 %".14", %".15"
  br i1 %".16", label %"unbox_from_int", label %"unbox_bad"
unbox_from_int:
  %".18" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".19" = load i8*, i8** %".18"
  %".20" = bitcast i8* %".19" to i64*
  %".21" = load i64, i64* %".20"
  %".22" = sitofp i64 %".21" to double
  ret double %".22"
unbox_bad:
  %".24" = getelementptr [34 x i8], [34 x i8]* @"str.TypeError_3a_20expected_20a_20float_20value", i32 0, i32 0
  call void @"silu_panic"(i8* %".24")
  unreachable
}

@"str.TypeError_3a_20expected_20a_20float_20value" = constant [34 x i8] c"TypeError: expected a float value\00"
define i1 @"unbox_bool"({i32, i8*}* %".1")
{
entry:
  %".3" = icmp eq {i32, i8*}* %".1", null
  br i1 %".3", label %"unbox_bad", label %"unbox_ok"
unbox_ok:
  %".5" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 0
  %".6" = load i32, i32* %".5"
  %".7" = icmp eq i32 %".6", 3
  br i1 %".7", label %"unbox_load", label %"unbox_bad"
unbox_load:
  %".9" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".10" = load i8*, i8** %".9"
  %".11" = bitcast i8* %".10" to i64*
  %".12" = load i64, i64* %".11"
  %".13" = icmp ne i64 %".12", 0
  ret i1 %".13"
unbox_bad:
  %".15" = getelementptr [33 x i8], [33 x i8]* @"str.TypeError_3a_20expected_20a_20bool_20value", i32 0, i32 0
  call void @"silu_panic"(i8* %".15")
  unreachable
}

@"str.TypeError_3a_20expected_20a_20bool_20value" = constant [33 x i8] c"TypeError: expected a bool value\00"
define i1 @"pyobj_identity_eq"({i32, i8*}* %".1", {i32, i8*}* %".2")
{
entry:
  %".4" = icmp eq {i32, i8*}* %".1", %".2"
  %".5" = icmp eq {i32, i8*}* %".1", null
  %".6" = icmp eq {i32, i8*}* %".2", null
  %".7" = or i1 %".5", %".6"
  br i1 %".7", label %"merge", label %"tags"
tags:
  %".9" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 0
  %".10" = load i32, i32* %".9"
  %".11" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 0
  %".12" = load i32, i32* %".11"
  %".13" = icmp eq i32 %".10", 6
  %".14" = icmp eq i32 %".12", 6
  %".15" = and i1 %".13", %".14"
  br i1 %".15", label %"both_inst", label %"merge"
both_inst:
  %".17" = call i8* @"pyobj_instance_ptr"({i32, i8*}* %".1")
  %".18" = call i8* @"pyobj_instance_ptr"({i32, i8*}* %".2")
  %".19" = icmp eq i8* %".17", %".18"
  br label %"merge"
merge:
  %".21" = phi  i1 [%".4", %"entry"], [%".4", %"tags"], [%".19", %"both_inst"]
  ret i1 %".21"
}

define {i32, i8*}* @"pyobj_pop_dispatch"({i32, i8*}* %".1", {i32, i8*}* %".2", {i32, i8*}* %".3", i64 %".4")
{
entry:
  %".6" = getelementptr [4 x i8], [4 x i8]* @"str.pop", i32 0, i32 0
  call void @"pyobj_require_tag"({i32, i8*}* %".1", i64 48, i8* %".6")
  %".8" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 0
  %".9" = load i32, i32* %".8"
  %".10" = icmp eq i32 %".9", 4
  br i1 %".10", label %"list_case", label %"dict_check"
list_case:
  %".24" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".25" = load i8*, i8** %".24"
  %".26" = bitcast i8* %".25" to {i64, i64, {i32, i8*}**}*
  %".27" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".26", i32 0, i32 0
  %".28" = load i64, i64* %".27"
  %".29" = icmp sgt i64 %".4", 1
  br i1 %".29", label %"pop_two_args", label %"pop_form"
dict_case:
  %".17" = icmp eq i64 %".4", 0
  br i1 %".17", label %"pop_no_key", label %"dict_pop"
dict_check:
  %".12" = icmp eq i32 %".9", 5
  br i1 %".12", label %"dict_case", label %"bad_receiver"
bad_receiver:
  %".14" = getelementptr [51 x i8], [51 x i8]* @"str.AttributeError_3a_20pop_20is_20not_20supported_20on_20this_20value", i32 0, i32 0
  call void @"silu_panic"(i8* %".14")
  unreachable
dict_pop:
  %".22" = call {i32, i8*}* @"dict_pop"({i32, i8*}* %".1", {i32, i8*}* %".2", {i32, i8*}* %".3")
  ret {i32, i8*}* %".22"
pop_no_key:
  %".19" = getelementptr [53 x i8], [53 x i8]* @"str.TypeError_3a_20pop_28_29_20takes_20at_20least_201_20argument_20_280_20given_29", i32 0, i32 0
  call void @"silu_panic"(i8* %".19")
  unreachable
pop_two_args:
  %".31" = getelementptr [52 x i8], [52 x i8]* @"str.TypeError_3a_20pop_28_29_20takes_20at_20most_201_20argument_20_282_20given_29", i32 0, i32 0
  call void @"silu_panic"(i8* %".31")
  unreachable
pop_form:
  %".34" = icmp eq i64 %".4", 0
  br i1 %".34", label %"pop_idx", label %"pop_bounds"
pop_empty:
  %".53" = getelementptr [32 x i8], [32 x i8]* @"str.IndexError_3a_20pop_20from_20empty_20list", i32 0, i32 0
  call void @"silu_panic"(i8* %".53")
  unreachable
pop_idx:
  %".36" = sub i64 %".28", 1
  br label %"pop_bad"
pop_bounds:
  call void @"pyobj_int_arg"({i32, i8*}* %".2")
  %".39" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 1
  %".40" = load i8*, i8** %".39"
  %".41" = bitcast i8* %".40" to i64*
  %".42" = load i64, i64* %".41"
  %".43" = icmp slt i64 %".42", 0
  %".44" = add i64 %".42", %".28"
  %".45" = select  i1 %".43", i64 %".44", i64 %".42"
  br label %"pop_bad"
pop_bad:
  %".47" = phi  i64 [%".36", %"pop_idx"], [%".45", %"pop_bounds"]
  %".48" = icmp sge i64 %".47", 0
  %".49" = icmp slt i64 %".47", %".28"
  %".50" = and i1 %".48", %".49"
  %".51" = icmp eq i64 %".28", 0
  br i1 %".51", label %"pop_empty", label %"pop_range_chk"
pop_range_chk:
  br i1 %".50", label %"pop_ok", label %"pop_range"
pop_range:
  %".57" = getelementptr [35 x i8], [35 x i8]* @"str.IndexError_3a_20pop_20index_20out_20of_20range", i32 0, i32 0
  call void @"silu_panic"(i8* %".57")
  unreachable
pop_ok:
  %".60" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".26", i32 0, i32 2
  %".61" = load {i32, i8*}**, {i32, i8*}*** %".60"
  %".62" = getelementptr {i32, i8*}*, {i32, i8*}** %".61", i64 %".47"
  %".63" = load {i32, i8*}*, {i32, i8*}** %".62"
  %".64" = sub i64 %".28", 1
  %".65" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".26", i32 0, i32 0
  store i64 %".64", i64* %".65"
  %"pop_i" = alloca i64
  store i64 %".47", i64* %"pop_i"
  br label %"pop_shift_cond"
pop_shift_cond:
  %".69" = load i64, i64* %"pop_i"
  %".70" = sub i64 %".28", 1
  %".71" = icmp slt i64 %".69", %".70"
  br i1 %".71", label %"pop_shift", label %"pop_done"
pop_shift:
  %".73" = load i64, i64* %"pop_i"
  %".74" = add i64 %".73", 1
  %".75" = getelementptr {i32, i8*}*, {i32, i8*}** %".61", i64 %".74"
  %".76" = load {i32, i8*}*, {i32, i8*}** %".75"
  %".77" = getelementptr {i32, i8*}*, {i32, i8*}** %".61", i64 %".73"
  store {i32, i8*}* %".76", {i32, i8*}** %".77"
  %".79" = add i64 %".73", 1
  store i64 %".79", i64* %"pop_i"
  br label %"pop_shift_cond"
pop_done:
  ret {i32, i8*}* %".63"
}

@"str.AttributeError_3a_20pop_20is_20not_20supported_20on_20this_20value" = constant [51 x i8] c"AttributeError: pop is not supported on this value\00"
@"str.TypeError_3a_20pop_28_29_20takes_20at_20least_201_20argument_20_280_20given_29" = constant [53 x i8] c"TypeError: pop() takes at least 1 argument (0 given)\00"
@"str.TypeError_3a_20pop_28_29_20takes_20at_20most_201_20argument_20_282_20given_29" = constant [52 x i8] c"TypeError: pop() takes at most 1 argument (2 given)\00"
@"str.IndexError_3a_20pop_20from_20empty_20list" = constant [32 x i8] c"IndexError: pop from empty list\00"
@"str.IndexError_3a_20pop_20index_20out_20of_20range" = constant [35 x i8] c"IndexError: pop index out of range\00"
define {i32, i8*}* @"pyobj_pop_def_dispatch"({i32, i8*}* %".1", {i32, i8*}* %".2", {i32, i8*}* %".3")
{
entry:
  %".5" = getelementptr [4 x i8], [4 x i8]* @"str.pop", i32 0, i32 0
  call void @"pyobj_require_tag"({i32, i8*}* %".1", i64 48, i8* %".5")
  %".7" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 0
  %".8" = load i32, i32* %".7"
  %".9" = icmp eq i32 %".8", 4
  br i1 %".9", label %"list_case", label %"dict_check"
list_case:
  %".18" = getelementptr [52 x i8], [52 x i8]* @"str.TypeError_3a_20pop_28_29_20takes_20at_20most_201_20argument_20_282_20given_29", i32 0, i32 0
  call void @"silu_panic"(i8* %".18")
  unreachable
dict_case:
  %".16" = call {i32, i8*}* @"dict_pop_def"({i32, i8*}* %".1", {i32, i8*}* %".2", {i32, i8*}* %".3")
  ret {i32, i8*}* %".16"
dict_check:
  %".11" = icmp eq i32 %".8", 5
  br i1 %".11", label %"dict_case", label %"bad_receiver"
bad_receiver:
  %".13" = getelementptr [51 x i8], [51 x i8]* @"str.AttributeError_3a_20pop_20is_20not_20supported_20on_20this_20value", i32 0, i32 0
  call void @"silu_panic"(i8* %".13")
  unreachable
}

define void @"pyobj_delete_dispatch"({i32, i8*}* %".1", {i32, i8*}* %".2")
{
entry:
  %".4" = getelementptr [12 x i8], [12 x i8]* @"str._5f_5fdelitem_5f_5f", i32 0, i32 0
  call void @"pyobj_require_tag"({i32, i8*}* %".1", i64 560, i8* %".4")
  %".6" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 0
  %".7" = load i32, i32* %".6"
  %".8" = icmp eq i32 %".7", 4
  br i1 %".8", label %"list_case", label %"dict_gate"
list_case:
  %".23" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".24" = load i8*, i8** %".23"
  %".25" = bitcast i8* %".24" to {i64, i64, {i32, i8*}**}*
  %".26" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".25", i32 0, i32 0
  %".27" = load i64, i64* %".26"
  %".28" = call i64 @"unbox_int"({i32, i8*}* %".2")
  %".29" = icmp slt i64 %".28", 0
  %".30" = add i64 %".28", %".27"
  %".31" = select  i1 %".29", i64 %".30", i64 %".28"
  %".32" = icmp sge i64 %".31", 0
  %".33" = icmp slt i64 %".31", %".27"
  %".34" = and i1 %".32", %".33"
  br i1 %".34", label %"del_ok", label %"del_bad"
dict_gate:
  %".10" = icmp eq i32 %".7", 5
  br i1 %".10", label %"dict_case", label %"tuple_gate"
dict_case:
  %".18" = call {i32, i8*}* @"dict_pop"({i32, i8*}* %".1", {i32, i8*}* %".2", {i32, i8*}* null)
  ret void
tuple_gate:
  %".12" = icmp eq i32 %".7", 9
  br i1 %".12", label %"tuple_case", label %"unsupported"
tuple_case:
  %".14" = getelementptr [53 x i8], [53 x i8]* @"str.TypeError_3a_20_27_25s_27_20object_20doesn_27t_20support_20item_20deletion", i32 0, i32 0
  %".15" = getelementptr [1 x i8], [1 x i8]* @"str.", i32 0, i32 0
  call void @"pyobj_panic_fmt"({i32, i8*}* %".1", i8* %".14", i8* %".15")
  unreachable
unsupported:
  %".20" = getelementptr [50 x i8], [50 x i8]* @"str.TypeError_3a_20cannot_20delete_20an_20item_20from_20this_20object", i32 0, i32 0
  call void @"silu_panic"(i8* %".20")
  unreachable
del_ok:
  %".39" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".25", i32 0, i32 2
  %".40" = load {i32, i8*}**, {i32, i8*}*** %".39"
  %"del_i" = alloca i64
  store i64 %".31", i64* %"del_i"
  br label %"del_shift_cond"
del_bad:
  %".36" = getelementptr [47 x i8], [47 x i8]* @"str.IndexError_3a_20list_20assignment_20index_20out_20of_20range", i32 0, i32 0
  call void @"silu_panic"(i8* %".36")
  unreachable
del_shift_cond:
  %".43" = load i64, i64* %"del_i"
  %".44" = add i64 %".43", 1
  %".45" = icmp slt i64 %".44", %".27"
  br i1 %".45", label %"del_shift", label %"del_done"
del_shift:
  %".47" = load i64, i64* %"del_i"
  %".48" = add i64 %".47", 1
  %".49" = getelementptr {i32, i8*}*, {i32, i8*}** %".40", i64 %".48"
  %".50" = load {i32, i8*}*, {i32, i8*}** %".49"
  %".51" = getelementptr {i32, i8*}*, {i32, i8*}** %".40", i64 %".47"
  store {i32, i8*}* %".50", {i32, i8*}** %".51"
  %".53" = add i64 %".47", 1
  store i64 %".53", i64* %"del_i"
  br label %"del_shift_cond"
del_done:
  %".56" = sub i64 %".27", 1
  %".57" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".25", i32 0, i32 0
  store i64 %".56", i64* %".57"
  %".59" = getelementptr {i32, i8*}*, {i32, i8*}** %".40", i64 %".56"
  store {i32, i8*}* null, {i32, i8*}** %".59"
  ret void
}

@"str.TypeError_3a_20_27_25s_27_20object_20doesn_27t_20support_20item_20deletion" = constant [53 x i8] c"TypeError: '%s' object doesn't support item deletion\00"
@"str.TypeError_3a_20cannot_20delete_20an_20item_20from_20this_20object" = constant [50 x i8] c"TypeError: cannot delete an item from this object\00"
define {i32, i8*}* @"pyobj_copy_dispatch"({i32, i8*}* %".1")
{
entry:
  %".3" = getelementptr [5 x i8], [5 x i8]* @"str.copy", i32 0, i32 0
  call void @"pyobj_require_tag"({i32, i8*}* %".1", i64 48, i8* %".3")
  %".5" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 0
  %".6" = load i32, i32* %".5"
  %".7" = icmp eq i32 %".6", 5
  br i1 %".7", label %"dict_case", label %"list_case"
dict_case:
  %".11" = call {i32, i8*}* @"create_dict"()
  call void @"dict_update"({i32, i8*}* %".11", {i32, i8*}* %".1")
  ret {i32, i8*}* %".11"
list_case:
  %".9" = call {i32, i8*}* @"list_copy"({i32, i8*}* %".1")
  ret {i32, i8*}* %".9"
}

@"str.copy" = constant [5 x i8] c"copy\00"
define i8* @"rawlist_new"(i64 %".1")
{
entry:
  %".3" = call i8* @"malloc"(i64 24)
  %".4" = bitcast i8* %".3" to {i64, i64, i8*}*
  %".5" = mul i64 %".1", 4
  %".6" = call i8* @"malloc"(i64 %".5")
  %".7" = getelementptr {i64, i64, i8*}, {i64, i64, i8*}* %".4", i32 0, i32 0
  store i64 0, i64* %".7"
  %".9" = getelementptr {i64, i64, i8*}, {i64, i64, i8*}* %".4", i32 0, i32 1
  store i64 4, i64* %".9"
  %".11" = getelementptr {i64, i64, i8*}, {i64, i64, i8*}* %".4", i32 0, i32 2
  store i8* %".6", i8** %".11"
  %".13" = bitcast {i64, i64, i8*}* %".4" to i8*
  ret i8* %".13"
}

define i64 @"rawlist_push"(i8* %".1", i64 %".2")
{
entry:
  %".4" = bitcast i8* %".1" to {i64, i64, i8*}*
  %".5" = getelementptr {i64, i64, i8*}, {i64, i64, i8*}* %".4", i32 0, i32 0
  %".6" = load i64, i64* %".5"
  %".7" = getelementptr {i64, i64, i8*}, {i64, i64, i8*}* %".4", i32 0, i32 1
  %".8" = load i64, i64* %".7"
  %".9" = icmp eq i64 %".6", %".8"
  br i1 %".9", label %"grow", label %"do_push"
grow:
  %".11" = mul i64 %".8", 2
  %".12" = mul i64 %".11", 8
  %".13" = call i8* @"malloc"(i64 %".12")
  %".14" = icmp sgt i64 %".6", 0
  br i1 %".14", label %"grow_copy", label %"do_push"
grow_copy:
  %".16" = getelementptr {i64, i64, i8*}, {i64, i64, i8*}* %".4", i32 0, i32 2
  %".17" = load i8*, i8** %".16"
  %".18" = mul i64 %".6", 8
  call void @"llvm.memcpy.p0i8.p0i8.i64"(i8* %".13", i8* %".17", i64 %".18", i1 0)
  %".20" = getelementptr {i64, i64, i8*}, {i64, i64, i8*}* %".4", i32 0, i32 1
  store i64 %".11", i64* %".20"
  %".22" = getelementptr {i64, i64, i8*}, {i64, i64, i8*}* %".4", i32 0, i32 2
  store i8* %".13", i8** %".22"
  br label %"do_push"
do_push:
  %".25" = getelementptr {i64, i64, i8*}, {i64, i64, i8*}* %".4", i32 0, i32 2
  %".26" = load i8*, i8** %".25"
  %".27" = getelementptr {i64, i64, i8*}, {i64, i64, i8*}* %".4", i32 0, i32 0
  %".28" = load i64, i64* %".27"
  %".29" = bitcast i8* %".26" to i64*
  %".30" = getelementptr i64, i64* %".29", i64 %".28"
  store i64 %".2", i64* %".30"
  %".32" = add i64 %".28", 1
  %".33" = getelementptr {i64, i64, i8*}, {i64, i64, i8*}* %".4", i32 0, i32 0
  store i64 %".32", i64* %".33"
  ret i64 %".32"
}

define i64 @"rawlist_pop"(i8* %".1")
{
entry:
  %".3" = bitcast i8* %".1" to {i64, i64, i8*}*
  %".4" = getelementptr {i64, i64, i8*}, {i64, i64, i8*}* %".3", i32 0, i32 0
  %".5" = load i64, i64* %".4"
  %".6" = icmp eq i64 %".5", 0
  br i1 %".6", label %"pop_empty", label %"pop_ok"
pop_empty:
  %".8" = getelementptr [32 x i8], [32 x i8]* @"str.IndexError_3a_20pop_20from_20empty_20list", i32 0, i32 0
  call void @"silu_panic"(i8* %".8")
  unreachable
pop_ok:
  %".11" = getelementptr {i64, i64, i8*}, {i64, i64, i8*}* %".3", i32 0, i32 2
  %".12" = load i8*, i8** %".11"
  %".13" = sub i64 %".5", 1
  %".14" = bitcast i8* %".12" to i64*
  %".15" = getelementptr i64, i64* %".14", i64 %".13"
  %".16" = load i64, i64* %".15"
  %".17" = sub i64 %".5", 1
  %".18" = getelementptr {i64, i64, i8*}, {i64, i64, i8*}* %".3", i32 0, i32 0
  store i64 %".17", i64* %".18"
  ret i64 %".16"
}

define {i32, i8*}* @"rawlist_to_pylist"(i8* %".1", i64 %".2")
{
entry:
  %".4" = bitcast i8* %".1" to {i64, i64, i8*}*
  %".5" = getelementptr {i64, i64, i8*}, {i64, i64, i8*}* %".4", i32 0, i32 2
  %".6" = load i8*, i8** %".5"
  %".7" = call {i32, i8*}* @"create_list"()
  %"cvt_i" = alloca i64
  store i64 0, i64* %"cvt_i"
  br label %"cvt_check"
cvt_check:
  %".10" = load i64, i64* %"cvt_i"
  %".11" = icmp slt i64 %".10", %".2"
  br i1 %".11", label %"cvt_body", label %"cvt_done"
cvt_body:
  %".13" = bitcast i8* %".6" to i64*
  %".14" = getelementptr i64, i64* %".13", i64 %".10"
  %".15" = load i64, i64* %".14"
  %".16" = call {i32, i8*}* @"create_int"(i64 %".15")
  %".17" = call {i32, i8*}* @"list_append"({i32, i8*}* %".7", {i32, i8*}* %".16")
  %".18" = add i64 %".10", 1
  store i64 %".18", i64* %"cvt_i"
  br label %"cvt_check"
cvt_done:
  ret {i32, i8*}* %".7"
}

define {i32, i8*}* @"rawlist_to_pylist_f64"(i8* %".1", i64 %".2")
{
entry:
  %".4" = bitcast i8* %".1" to {i64, i64, i8*}*
  %".5" = getelementptr {i64, i64, i8*}, {i64, i64, i8*}* %".4", i32 0, i32 2
  %".6" = load i8*, i8** %".5"
  %".7" = call {i32, i8*}* @"create_list"()
  %"cvt_i" = alloca i64
  store i64 0, i64* %"cvt_i"
  br label %"cvt_check"
cvt_check:
  %".10" = load i64, i64* %"cvt_i"
  %".11" = icmp slt i64 %".10", %".2"
  br i1 %".11", label %"cvt_body", label %"cvt_done"
cvt_body:
  %".13" = bitcast i8* %".6" to i64*
  %".14" = getelementptr i64, i64* %".13", i64 %".10"
  %".15" = load i64, i64* %".14"
  %".16" = bitcast i64 %".15" to double
  %".17" = call {i32, i8*}* @"create_float"(double %".16")
  %".18" = call {i32, i8*}* @"list_append"({i32, i8*}* %".7", {i32, i8*}* %".17")
  %".19" = add i64 %".10", 1
  store i64 %".19", i64* %"cvt_i"
  br label %"cvt_check"
cvt_done:
  ret {i32, i8*}* %".7"
}

define i8* @"pylist_to_rawlist"({i32, i8*}* %".1")
{
entry:
  %".3" = icmp eq {i32, i8*}* %".1", null
  br i1 %".3", label %"p2r_bad_tag", label %"p2r_is_list"
p2r_is_list:
  %".5" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 0
  %".6" = load i32, i32* %".5"
  %".7" = icmp eq i32 %".6", 4
  br i1 %".7", label %"p2r_ok", label %"p2r_bad_tag"
p2r_ok:
  %".9" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".10" = load i8*, i8** %".9"
  %".11" = bitcast i8* %".10" to {i64, i64, {i32, i8*}**}*
  %".12" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".11", i32 0, i32 0
  %".13" = load i64, i64* %".12"
  %".14" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".11", i32 0, i32 2
  %".15" = load {i32, i8*}**, {i32, i8*}*** %".14"
  %".16" = call i8* @"rawlist_new"(i64 8)
  %"p2r_i" = alloca i64
  store i64 0, i64* %"p2r_i"
  br label %"p2r_check"
p2r_check:
  %".19" = load i64, i64* %"p2r_i"
  %".20" = icmp slt i64 %".19", %".13"
  br i1 %".20", label %"p2r_body", label %"p2r_done"
p2r_body:
  %".22" = getelementptr {i32, i8*}*, {i32, i8*}** %".15", i64 %".19"
  %".23" = load {i32, i8*}*, {i32, i8*}** %".22"
  %".24" = icmp eq {i32, i8*}* %".23", null
  br i1 %".24", label %"p2r_bad_elem", label %"p2r_tag"
p2r_tag:
  %".26" = getelementptr {i32, i8*}, {i32, i8*}* %".23", i32 0, i32 0
  %".27" = load i32, i32* %".26"
  %".28" = getelementptr {i32, i8*}, {i32, i8*}* %".23", i32 0, i32 1
  %".29" = load i8*, i8** %".28"
  %".30" = icmp eq i32 %".27", 0
  %".31" = icmp eq i32 %".27", 3
  %".32" = icmp eq i32 %".27", 6
  %".33" = or i1 %".30", %".31"
  %".34" = or i1 %".33", %".32"
  br i1 %".34", label %"p2r_word", label %"p2r_bad_elem"
p2r_word:
  %".36" = icmp eq i32 %".27", 6
  %".37" = bitcast i8* %".29" to {i64, i8*}*
  %".38" = getelementptr {i64, i8*}, {i64, i8*}* %".37", i32 0, i32 1
  %".39" = bitcast i8** %".38" to i64*
  %".40" = bitcast i8* %".29" to i64*
  %".41" = select  i1 %".36", i64* %".39", i64* %".40"
  %".42" = load i64, i64* %".41"
  %".43" = call i64 @"rawlist_push"(i8* %".16", i64 %".42")
  %".44" = add i64 %".19", 1
  store i64 %".44", i64* %"p2r_i"
  br label %"p2r_check"
p2r_done:
  ret i8* %".16"
p2r_bad_elem:
  %".48" = getelementptr [33 x i8], [33 x i8]* @"str.TypeError_3a_20expected_20an_20int_20value", i32 0, i32 0
  call void @"silu_panic"(i8* %".48")
  unreachable
p2r_bad_tag:
  %".51" = getelementptr [27 x i8], [27 x i8]* @"str.TypeError_3a_20expected_20a_20list", i32 0, i32 0
  call void @"silu_panic"(i8* %".51")
  unreachable
}

@"str.TypeError_3a_20expected_20a_20list" = constant [27 x i8] c"TypeError: expected a list\00"
define i8* @"pylist_to_rawlist_f64"({i32, i8*}* %".1")
{
entry:
  %".3" = icmp eq {i32, i8*}* %".1", null
  br i1 %".3", label %"p2rf_bad_tag", label %"p2rf_is_list"
p2rf_is_list:
  %".5" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 0
  %".6" = load i32, i32* %".5"
  %".7" = icmp eq i32 %".6", 4
  br i1 %".7", label %"p2rf_ok", label %"p2rf_bad_tag"
p2rf_ok:
  %".9" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".10" = load i8*, i8** %".9"
  %".11" = bitcast i8* %".10" to {i64, i64, {i32, i8*}**}*
  %".12" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".11", i32 0, i32 0
  %".13" = load i64, i64* %".12"
  %".14" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".11", i32 0, i32 2
  %".15" = load {i32, i8*}**, {i32, i8*}*** %".14"
  %".16" = call i8* @"rawlist_new"(i64 8)
  %"p2rf_i" = alloca i64
  store i64 0, i64* %"p2rf_i"
  br label %"p2rf_check"
p2rf_check:
  %".19" = load i64, i64* %"p2rf_i"
  %".20" = icmp slt i64 %".19", %".13"
  br i1 %".20", label %"p2rf_body", label %"p2rf_done"
p2rf_body:
  %".22" = getelementptr {i32, i8*}*, {i32, i8*}** %".15", i64 %".19"
  %".23" = load {i32, i8*}*, {i32, i8*}** %".22"
  %".24" = icmp eq {i32, i8*}* %".23", null
  br i1 %".24", label %"p2rf_bad_elem", label %"p2rf_tag"
p2rf_tag:
  %".26" = getelementptr {i32, i8*}, {i32, i8*}* %".23", i32 0, i32 0
  %".27" = load i32, i32* %".26"
  %".28" = icmp eq i32 %".27", 1
  br i1 %".28", label %"p2rf_load", label %"p2rf_int_chk"
p2rf_int_chk:
  %".30" = icmp eq i32 %".27", 0
  %".31" = icmp eq i32 %".27", 3
  %".32" = or i1 %".30", %".31"
  br i1 %".32", label %"p2rf_from_int", label %"p2rf_bad_elem"
p2rf_load:
  %".34" = getelementptr {i32, i8*}, {i32, i8*}* %".23", i32 0, i32 1
  %".35" = load i8*, i8** %".34"
  %".36" = bitcast i8* %".35" to double*
  %".37" = load double, double* %".36"
  %".38" = bitcast double %".37" to i64
  br label %"p2rf_push"
p2rf_from_int:
  %".40" = getelementptr {i32, i8*}, {i32, i8*}* %".23", i32 0, i32 1
  %".41" = load i8*, i8** %".40"
  %".42" = bitcast i8* %".41" to i64*
  %".43" = load i64, i64* %".42"
  %".44" = sitofp i64 %".43" to double
  %".45" = bitcast double %".44" to i64
  br label %"p2rf_push"
p2rf_push:
  %".47" = phi  i64 [%".38", %"p2rf_load"], [%".45", %"p2rf_from_int"]
  %".48" = call i64 @"rawlist_push"(i8* %".16", i64 %".47")
  %".49" = add i64 %".19", 1
  store i64 %".49", i64* %"p2rf_i"
  br label %"p2rf_check"
p2rf_done:
  ret i8* %".16"
p2rf_bad_elem:
  %".53" = getelementptr [34 x i8], [34 x i8]* @"str.TypeError_3a_20expected_20a_20float_20value", i32 0, i32 0
  call void @"silu_panic"(i8* %".53")
  unreachable
p2rf_bad_tag:
  %".56" = getelementptr [27 x i8], [27 x i8]* @"str.TypeError_3a_20expected_20a_20list", i32 0, i32 0
  call void @"silu_panic"(i8* %".56")
  unreachable
}

define i64 @"rawlist_len"(i8* %".1")
{
entry:
  %".3" = bitcast i8* %".1" to {i64, i64, i8*}*
  %".4" = getelementptr {i64, i64, i8*}, {i64, i64, i8*}* %".3", i32 0, i32 0
  %".5" = load i64, i64* %".4"
  ret i64 %".5"
}

define i64 @"rawdict_int_entry_of"(i8* %".1", i64 %".2")
{
entry:
  %".4" = bitcast i8* %".1" to {i64, i64, i64, i64, i64*, i64*, i64*}*
  %".5" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".4", i32 0, i32 3
  %".6" = load i64, i64* %".5"
  %"probe_slot" = alloca i64
  %".7" = and i64 %".2", %".6"
  store i64 %".7", i64* %"probe_slot"
  br label %"probe_test"
probe_test:
  %".10" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".4", i32 0, i32 4
  %".11" = load i64*, i64** %".10"
  %".12" = load i64, i64* %"probe_slot"
  %".13" = getelementptr i64, i64* %".11", i64 %".12"
  %".14" = load i64, i64* %".13"
  %".15" = icmp eq i64 %".14", 0
  br i1 %".15", label %"miss", label %"probe_tomb"
probe_tomb:
  %".17" = icmp eq i64 %".14", -1
  br i1 %".17", label %"probe_step", label %"probe_match"
probe_match:
  %".19" = sub i64 %".14", 1
  %".20" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".4", i32 0, i32 5
  %".21" = load i64*, i64** %".20"
  %".22" = getelementptr i64, i64* %".21", i64 %".19"
  %".23" = load i64, i64* %".22"
  %".24" = icmp eq i64 %".23", %".2"
  br i1 %".24", label %"hit", label %"probe_step"
hit:
  ret i64 %".19"
probe_step:
  %".27" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".4", i32 0, i32 3
  %".28" = load i64, i64* %".27"
  %".29" = add i64 %".12", 1
  %".30" = and i64 %".29", %".28"
  store i64 %".30", i64* %"probe_slot"
  br label %"probe_test"
miss:
  ret i64 -1
}

define void @"rawdict_reindex"(i8* %".1", i64 %".2")
{
entry:
  %".4" = bitcast i8* %".1" to {i64, i64, i64, i64, i64*, i64*, i64*}*
  %".5" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".4", i32 0, i32 4
  %".6" = load i64*, i64** %".5"
  %".7" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".4", i32 0, i32 5
  %".8" = load i64*, i64** %".7"
  %".9" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".4", i32 0, i32 6
  %".10" = load i64*, i64** %".9"
  %".11" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".4", i32 0, i32 1
  %".12" = load i64, i64* %".11"
  %".13" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".4", i32 0, i32 2
  %".14" = load i64, i64* %".13"
  %".15" = sub i64 %".2", 1
  %".16" = call i8* @"calloc"(i64 %".2", i64 8)
  %".17" = bitcast i8* %".16" to i64*
  %".18" = mul i64 %".14", 8
  %".19" = call i8* @"malloc"(i64 %".18")
  %".20" = bitcast i8* %".19" to i64*
  %".21" = call i8* @"malloc"(i64 %".18")
  %".22" = bitcast i8* %".21" to i64*
  %"re_i" = alloca i64
  %"re_live" = alloca i64
  %"re_slot" = alloca i64
  store i64 0, i64* %"re_i"
  store i64 0, i64* %"re_live"
  br label %"scan_cond"
scan_cond:
  %".26" = load i64, i64* %"re_i"
  %".27" = icmp slt i64 %".26", %".12"
  br i1 %".27", label %"scan_body", label %"scan_done"
scan_body:
  %".29" = getelementptr i64, i64* %".8", i64 %".26"
  %".30" = load i64, i64* %".29"
  %".31" = call i64 @"rawdict_int_entry_of"(i8* %".1", i64 %".30")
  %".32" = icmp eq i64 %".31", %".26"
  br i1 %".32", label %"place_start", label %"scan_step"
place_start:
  %".34" = getelementptr i64, i64* %".10", i64 %".26"
  %".35" = load i64, i64* %".34"
  %".36" = load i64, i64* %"re_live"
  %".37" = getelementptr i64, i64* %".20", i64 %".36"
  store i64 %".30", i64* %".37"
  %".39" = getelementptr i64, i64* %".22", i64 %".36"
  store i64 %".35", i64* %".39"
  %".41" = and i64 %".30", %".15"
  store i64 %".41", i64* %"re_slot"
  br label %"place_probe"
place_probe:
  %".44" = load i64, i64* %"re_slot"
  %".45" = getelementptr i64, i64* %".17", i64 %".44"
  %".46" = load i64, i64* %".45"
  %".47" = icmp ne i64 %".46", 0
  br i1 %".47", label %"place_step", label %"place_store"
place_store:
  %".49" = add i64 %".36", 1
  %".50" = getelementptr i64, i64* %".17", i64 %".44"
  store i64 %".49", i64* %".50"
  %".52" = add i64 %".36", 1
  store i64 %".52", i64* %"re_live"
  br label %"scan_step"
place_step:
  %".55" = add i64 %".44", 1
  %".56" = and i64 %".55", %".15"
  store i64 %".56", i64* %"re_slot"
  br label %"place_probe"
scan_step:
  %".59" = add i64 %".26", 1
  store i64 %".59", i64* %"re_i"
  br label %"scan_cond"
scan_done:
  %".62" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".4", i32 0, i32 3
  store i64 %".15", i64* %".62"
  %".64" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".4", i32 0, i32 4
  store i64* %".17", i64** %".64"
  %".66" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".4", i32 0, i32 5
  store i64* %".20", i64** %".66"
  %".68" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".4", i32 0, i32 6
  store i64* %".22", i64** %".68"
  %".70" = load i64, i64* %"re_live"
  %".71" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".4", i32 0, i32 1
  store i64 %".70", i64* %".71"
  %".73" = bitcast i64* %".6" to i8*
  call void @"free"(i8* %".73")
  %".75" = bitcast i64* %".8" to i8*
  call void @"free"(i8* %".75")
  %".77" = bitcast i64* %".10" to i8*
  call void @"free"(i8* %".77")
  ret void
}

define i8* @"rawdict_new"()
{
entry:
  %".2" = call i8* @"malloc"(i64 56)
  %".3" = bitcast i8* %".2" to {i64, i64, i64, i64, i64*, i64*, i64*}*
  %".4" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".3", i32 0, i32 0
  store i64 0, i64* %".4"
  %".6" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".3", i32 0, i32 1
  store i64 0, i64* %".6"
  %".8" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".3", i32 0, i32 2
  store i64 8, i64* %".8"
  %".10" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".3", i32 0, i32 3
  store i64 7, i64* %".10"
  %".12" = call i8* @"calloc"(i64 8, i64 8)
  %".13" = bitcast i8* %".12" to i64*
  %".14" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".3", i32 0, i32 4
  store i64* %".13", i64** %".14"
  %".16" = call i8* @"malloc"(i64 64)
  %".17" = bitcast i8* %".16" to i64*
  %".18" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".3", i32 0, i32 5
  store i64* %".17", i64** %".18"
  %".20" = call i8* @"malloc"(i64 64)
  %".21" = bitcast i8* %".20" to i64*
  %".22" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".3", i32 0, i32 6
  store i64* %".21", i64** %".22"
  %".24" = bitcast {i64, i64, i64, i64, i64*, i64*, i64*}* %".3" to i8*
  ret i8* %".24"
}

define void @"rawdict_set"(i8* %".1", i64 %".2", i64 %".3")
{
entry:
  %".5" = bitcast i8* %".1" to {i64, i64, i64, i64, i64*, i64*, i64*}*
  %"rd_slot" = alloca i64
  %"rd_tomb" = alloca i64
  %"rd_size" = alloca i64
  br label %"probe_start"
rehash:
  %".7" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".5", i32 0, i32 0
  %".8" = load i64, i64* %".7"
  store i64 8, i64* %"rd_size"
  br label %"size_check"
size_check:
  %".11" = load i64, i64* %"rd_size"
  %".12" = add i64 %".8", 1
  %".13" = mul i64 %".12", 3
  %".14" = mul i64 %".11", 2
  %".15" = icmp sgt i64 %".13", %".14"
  br i1 %".15", label %"size_grow", label %"size_done"
size_grow:
  %".17" = mul i64 %".11", 2
  store i64 %".17", i64* %"rd_size"
  br label %"size_check"
size_done:
  %".20" = load i64, i64* %"rd_size"
  call void @"rawdict_reindex"(i8* %".1", i64 %".20")
  br label %"probe_start"
probe_start:
  store i64 -1, i64* %"rd_tomb"
  %".24" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".5", i32 0, i32 3
  %".25" = load i64, i64* %".24"
  %".26" = and i64 %".2", %".25"
  store i64 %".26", i64* %"rd_slot"
  br label %"probe_test"
probe_test:
  %".29" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".5", i32 0, i32 4
  %".30" = load i64*, i64** %".29"
  %".31" = load i64, i64* %"rd_slot"
  %".32" = getelementptr i64, i64* %".30", i64 %".31"
  %".33" = load i64, i64* %".32"
  %".34" = icmp eq i64 %".33", 0
  br i1 %".34", label %"insert_check", label %"probe_tomb"
probe_tomb:
  %".36" = icmp eq i64 %".33", -1
  br i1 %".36", label %"tomb_note", label %"probe_match"
tomb_note:
  %".38" = load i64, i64* %"rd_tomb"
  %".39" = icmp eq i64 %".38", -1
  br i1 %".39", label %"tomb_store", label %"probe_step"
tomb_store:
  store i64 %".31", i64* %"rd_tomb"
  br label %"probe_step"
probe_match:
  %".43" = sub i64 %".33", 1
  %".44" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".5", i32 0, i32 5
  %".45" = load i64*, i64** %".44"
  %".46" = getelementptr i64, i64* %".45", i64 %".43"
  %".47" = load i64, i64* %".46"
  %".48" = icmp eq i64 %".47", %".2"
  br i1 %".48", label %"overwrite", label %"probe_step"
overwrite:
  %".50" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".5", i32 0, i32 6
  %".51" = load i64*, i64** %".50"
  %".52" = getelementptr i64, i64* %".51", i64 %".43"
  store i64 %".3", i64* %".52"
  ret void
probe_step:
  %".55" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".5", i32 0, i32 3
  %".56" = load i64, i64* %".55"
  %".57" = add i64 %".31", 1
  %".58" = and i64 %".57", %".56"
  store i64 %".58", i64* %"rd_slot"
  br label %"probe_test"
insert_check:
  %".61" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".5", i32 0, i32 1
  %".62" = load i64, i64* %".61"
  %".63" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".5", i32 0, i32 3
  %".64" = load i64, i64* %".63"
  %".65" = add i64 %".62", 1
  %".66" = mul i64 %".65", 3
  %".67" = add i64 %".64", 1
  %".68" = mul i64 %".67", 2
  %".69" = icmp sgt i64 %".66", %".68"
  br i1 %".69", label %"rehash", label %"insert"
insert:
  %".71" = load i64, i64* %"rd_tomb"
  %".72" = icmp ne i64 %".71", -1
  %".73" = load i64, i64* %"rd_slot"
  %".74" = select  i1 %".72", i64 %".71", i64 %".73"
  store i64 %".74", i64* %"rd_slot"
  %".76" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".5", i32 0, i32 1
  %".77" = load i64, i64* %".76"
  %".78" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".5", i32 0, i32 2
  %".79" = load i64, i64* %".78"
  %".80" = icmp eq i64 %".77", %".79"
  br i1 %".80", label %"grow", label %"do_insert"
grow:
  %".82" = mul i64 %".79", 2
  %".83" = mul i64 %".82", 8
  %".84" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".5", i32 0, i32 5
  %".85" = load i64*, i64** %".84"
  %".86" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".5", i32 0, i32 6
  %".87" = load i64*, i64** %".86"
  %".88" = call i8* @"malloc"(i64 %".83")
  %".89" = bitcast i8* %".88" to i64*
  %".90" = call i8* @"malloc"(i64 %".83")
  %".91" = bitcast i8* %".90" to i64*
  %".92" = mul i64 %".77", 8
  %".93" = bitcast i64* %".89" to i8*
  %".94" = bitcast i64* %".85" to i8*
  call void @"llvm.memcpy.p0i8.p0i8.i64"(i8* %".93", i8* %".94", i64 %".92", i1 0)
  %".96" = bitcast i64* %".91" to i8*
  %".97" = bitcast i64* %".87" to i8*
  call void @"llvm.memcpy.p0i8.p0i8.i64"(i8* %".96", i8* %".97", i64 %".92", i1 0)
  %".99" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".5", i32 0, i32 2
  store i64 %".82", i64* %".99"
  %".101" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".5", i32 0, i32 5
  store i64* %".89", i64** %".101"
  %".103" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".5", i32 0, i32 6
  store i64* %".91", i64** %".103"
  %".105" = bitcast i64* %".85" to i8*
  call void @"free"(i8* %".105")
  %".107" = bitcast i64* %".87" to i8*
  call void @"free"(i8* %".107")
  br label %"do_insert"
do_insert:
  %".110" = load i64, i64* %"rd_slot"
  %".111" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".5", i32 0, i32 5
  %".112" = load i64*, i64** %".111"
  %".113" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".5", i32 0, i32 6
  %".114" = load i64*, i64** %".113"
  %".115" = getelementptr i64, i64* %".112", i64 %".77"
  store i64 %".2", i64* %".115"
  %".117" = getelementptr i64, i64* %".114", i64 %".77"
  store i64 %".3", i64* %".117"
  %".119" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".5", i32 0, i32 4
  %".120" = load i64*, i64** %".119"
  %".121" = add i64 %".77", 1
  %".122" = getelementptr i64, i64* %".120", i64 %".110"
  store i64 %".121", i64* %".122"
  %".124" = add i64 %".77", 1
  %".125" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".5", i32 0, i32 1
  store i64 %".124", i64* %".125"
  %".127" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".5", i32 0, i32 0
  %".128" = load i64, i64* %".127"
  %".129" = add i64 %".128", 1
  %".130" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".5", i32 0, i32 0
  store i64 %".129", i64* %".130"
  ret void
}

define i64 @"rawdict_get"(i8* %".1", i64 %".2")
{
entry:
  %".4" = bitcast i8* %".1" to {i64, i64, i64, i64, i64*, i64*, i64*}*
  %".5" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".4", i32 0, i32 3
  %".6" = load i64, i64* %".5"
  %"rdg_slot" = alloca i64
  %".7" = and i64 %".2", %".6"
  store i64 %".7", i64* %"rdg_slot"
  br label %"probe_test"
probe_test:
  %".10" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".4", i32 0, i32 4
  %".11" = load i64*, i64** %".10"
  %".12" = load i64, i64* %"rdg_slot"
  %".13" = getelementptr i64, i64* %".11", i64 %".12"
  %".14" = load i64, i64* %".13"
  %".15" = icmp eq i64 %".14", 0
  br i1 %".15", label %"key_error", label %"probe_tomb"
probe_tomb:
  %".17" = icmp eq i64 %".14", -1
  br i1 %".17", label %"probe_step", label %"probe_match"
probe_match:
  %".19" = sub i64 %".14", 1
  %".20" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".4", i32 0, i32 5
  %".21" = load i64*, i64** %".20"
  %".22" = getelementptr i64, i64* %".21", i64 %".19"
  %".23" = load i64, i64* %".22"
  %".24" = icmp eq i64 %".23", %".2"
  br i1 %".24", label %"found", label %"probe_step"
found:
  %".26" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".4", i32 0, i32 6
  %".27" = load i64*, i64** %".26"
  %".28" = getelementptr i64, i64* %".27", i64 %".19"
  %".29" = load i64, i64* %".28"
  ret i64 %".29"
probe_step:
  %".31" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".4", i32 0, i32 3
  %".32" = load i64, i64* %".31"
  %".33" = add i64 %".12", 1
  %".34" = and i64 %".33", %".32"
  store i64 %".34", i64* %"rdg_slot"
  br label %"probe_test"
key_error:
  %".37" = getelementptr [24 x i8], [24 x i8]* @"str.KeyError_3a_20key_20not_20found", i32 0, i32 0
  call void @"silu_panic"(i8* %".37")
  unreachable
}

define i64 @"rawdict_del"(i8* %".1", i64 %".2")
{
entry:
  %".4" = bitcast i8* %".1" to {i64, i64, i64, i64, i64*, i64*, i64*}*
  %".5" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".4", i32 0, i32 3
  %".6" = load i64, i64* %".5"
  %"rdd_slot" = alloca i64
  %".7" = and i64 %".2", %".6"
  store i64 %".7", i64* %"rdd_slot"
  br label %"probe_test"
probe_test:
  %".10" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".4", i32 0, i32 4
  %".11" = load i64*, i64** %".10"
  %".12" = load i64, i64* %"rdd_slot"
  %".13" = getelementptr i64, i64* %".11", i64 %".12"
  %".14" = load i64, i64* %".13"
  %".15" = icmp eq i64 %".14", 0
  br i1 %".15", label %"key_error", label %"probe_tomb"
probe_tomb:
  %".17" = icmp eq i64 %".14", -1
  br i1 %".17", label %"probe_step", label %"probe_match"
probe_match:
  %".19" = sub i64 %".14", 1
  %".20" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".4", i32 0, i32 5
  %".21" = load i64*, i64** %".20"
  %".22" = getelementptr i64, i64* %".21", i64 %".19"
  %".23" = load i64, i64* %".22"
  %".24" = icmp eq i64 %".23", %".2"
  br i1 %".24", label %"found", label %"probe_step"
found:
  %".26" = getelementptr i64, i64* %".11", i64 %".12"
  store i64 -1, i64* %".26"
  %".28" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".4", i32 0, i32 0
  %".29" = load i64, i64* %".28"
  %".30" = sub i64 %".29", 1
  %".31" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".4", i32 0, i32 0
  store i64 %".30", i64* %".31"
  %".33" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".4", i32 0, i32 6
  %".34" = load i64*, i64** %".33"
  %".35" = getelementptr i64, i64* %".34", i64 %".19"
  %".36" = load i64, i64* %".35"
  ret i64 %".36"
probe_step:
  %".38" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".4", i32 0, i32 3
  %".39" = load i64, i64* %".38"
  %".40" = add i64 %".12", 1
  %".41" = and i64 %".40", %".39"
  store i64 %".41", i64* %"rdd_slot"
  br label %"probe_test"
key_error:
  %".44" = getelementptr [24 x i8], [24 x i8]* @"str.KeyError_3a_20key_20not_20found", i32 0, i32 0
  call void @"silu_panic"(i8* %".44")
  unreachable
}

define {i32, i8*}* @"rawdict_to_pydict_ii"(i8* %".1")
{
entry:
  %".3" = bitcast i8* %".1" to {i64, i64, i64, i64, i64*, i64*, i64*}*
  %".4" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".3", i32 0, i32 1
  %".5" = load i64, i64* %".4"
  %".6" = call {i32, i8*}* @"create_dict"()
  %"cvt_i" = alloca i64
  store i64 0, i64* %"cvt_i"
  br label %"cvt_check"
cvt_check:
  %".9" = load i64, i64* %"cvt_i"
  %".10" = icmp slt i64 %".9", %".5"
  br i1 %".10", label %"cvt_body", label %"cvt_done"
cvt_body:
  %".12" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".3", i32 0, i32 5
  %".13" = load i64*, i64** %".12"
  %".14" = getelementptr i64, i64* %".13", i64 %".9"
  %".15" = load i64, i64* %".14"
  %".16" = call i64 @"rawdict_int_entry_of"(i8* %".1", i64 %".15")
  %".17" = icmp eq i64 %".16", %".9"
  br i1 %".17", label %"cvt_emit", label %"cvt_step"
cvt_emit:
  %".19" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".3", i32 0, i32 6
  %".20" = load i64*, i64** %".19"
  %".21" = call {i32, i8*}* @"create_int"(i64 %".15")
  %".22" = getelementptr i64, i64* %".20", i64 %".9"
  %".23" = load i64, i64* %".22"
  %".24" = call {i32, i8*}* @"create_int"(i64 %".23")
  call void @"dict_set"({i32, i8*}* %".6", {i32, i8*}* %".21", {i32, i8*}* %".24")
  br label %"cvt_step"
cvt_step:
  %".27" = add i64 %".9", 1
  store i64 %".27", i64* %"cvt_i"
  br label %"cvt_check"
cvt_done:
  ret {i32, i8*}* %".6"
}

define {i32, i8*}* @"rawdict_to_pydict_if"(i8* %".1")
{
entry:
  %".3" = bitcast i8* %".1" to {i64, i64, i64, i64, i64*, i64*, i64*}*
  %".4" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".3", i32 0, i32 1
  %".5" = load i64, i64* %".4"
  %".6" = call {i32, i8*}* @"create_dict"()
  %"cvt_i" = alloca i64
  store i64 0, i64* %"cvt_i"
  br label %"cvt_check"
cvt_check:
  %".9" = load i64, i64* %"cvt_i"
  %".10" = icmp slt i64 %".9", %".5"
  br i1 %".10", label %"cvt_body", label %"cvt_done"
cvt_body:
  %".12" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".3", i32 0, i32 5
  %".13" = load i64*, i64** %".12"
  %".14" = getelementptr i64, i64* %".13", i64 %".9"
  %".15" = load i64, i64* %".14"
  %".16" = call i64 @"rawdict_int_entry_of"(i8* %".1", i64 %".15")
  %".17" = icmp eq i64 %".16", %".9"
  br i1 %".17", label %"cvt_emit", label %"cvt_step"
cvt_emit:
  %".19" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".3", i32 0, i32 6
  %".20" = load i64*, i64** %".19"
  %".21" = call {i32, i8*}* @"create_int"(i64 %".15")
  %".22" = getelementptr i64, i64* %".20", i64 %".9"
  %".23" = load i64, i64* %".22"
  %".24" = bitcast i64 %".23" to double
  %".25" = call {i32, i8*}* @"create_float"(double %".24")
  call void @"dict_set"({i32, i8*}* %".6", {i32, i8*}* %".21", {i32, i8*}* %".25")
  br label %"cvt_step"
cvt_step:
  %".28" = add i64 %".9", 1
  store i64 %".28", i64* %"cvt_i"
  br label %"cvt_check"
cvt_done:
  ret {i32, i8*}* %".6"
}

@"char1_pool" = global [256 x i8*] zeroinitializer
@"str.TypeError_3a_20expected_20str" = constant [24 x i8] c"TypeError: expected str\00"
@"str.TypeError_3a_20None_20cannot_20be_20used_20as_20str" = constant [38 x i8] c"TypeError: None cannot be used as str\00"
define i64 @"rawutf8_cp_count"(i8* %".1", i64 %".2")
{
entry:
  %"cpc_i" = alloca i64
  %"cpc_n" = alloca i64
  store i64 0, i64* %"cpc_i"
  store i64 0, i64* %"cpc_n"
  br label %"count_cond"
count_cond:
  %".7" = load i64, i64* %"cpc_i"
  %".8" = icmp slt i64 %".7", %".2"
  br i1 %".8", label %"count_body", label %"count_done"
count_body:
  %".10" = getelementptr i8, i8* %".1", i64 %".7"
  %".11" = load i8, i8* %".10"
  %".12" = and i8 %".11", 192
  %".13" = icmp ne i8 %".12", 128
  %".14" = load i64, i64* %"cpc_n"
  %".15" = add i64 %".14", 1
  %".16" = select  i1 %".13", i64 %".15", i64 %".14"
  store i64 %".16", i64* %"cpc_n"
  %".18" = add i64 %".7", 1
  store i64 %".18", i64* %"cpc_i"
  br label %"count_cond"
count_done:
  %".21" = load i64, i64* %"cpc_n"
  ret i64 %".21"
}

define i8* @"rawstr_new_copy"(i8* %".1", i64 %".2")
{
entry:
  %".4" = call i8* @"malloc"(i64 %".2")
  call void @"llvm.memcpy.p0i8.p0i8.i64"(i8* %".4", i8* %".1", i64 %".2", i1 0)
  %".6" = call i64 @"rawutf8_cp_count"(i8* %".1", i64 %".2")
  %".7" = call i8* @"malloc"(i64 32)
  %".8" = bitcast i8* %".7" to {i64, i64, i8*, i64}*
  %".9" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".8", i32 0, i32 0
  store i64 %".2", i64* %".9"
  %".11" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".8", i32 0, i32 1
  store i64 %".2", i64* %".11"
  %".13" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".8", i32 0, i32 2
  store i8* %".4", i8** %".13"
  %".15" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".8", i32 0, i32 3
  store i64 %".6", i64* %".15"
  %".17" = bitcast {i64, i64, i8*, i64}* %".8" to i8*
  ret i8* %".17"
}

define i8* @"rawstr_copy"(i8* %".1")
{
entry:
  %".3" = bitcast i8* %".1" to {i64, i64, i8*, i64}*
  %".4" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".3", i32 0, i32 0
  %".5" = load i64, i64* %".4"
  %".6" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".3", i32 0, i32 2
  %".7" = load i8*, i8** %".6"
  %".8" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".3", i32 0, i32 3
  %".9" = load i64, i64* %".8"
  %".10" = call i8* @"malloc"(i64 %".5")
  call void @"llvm.memcpy.p0i8.p0i8.i64"(i8* %".10", i8* %".7", i64 %".5", i1 0)
  %".12" = call i8* @"malloc"(i64 32)
  %".13" = bitcast i8* %".12" to {i64, i64, i8*, i64}*
  %".14" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".13", i32 0, i32 0
  store i64 %".5", i64* %".14"
  %".16" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".13", i32 0, i32 1
  store i64 %".5", i64* %".16"
  %".18" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".13", i32 0, i32 2
  store i8* %".10", i8** %".18"
  %".20" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".13", i32 0, i32 3
  store i64 %".9", i64* %".20"
  %".22" = bitcast {i64, i64, i8*, i64}* %".13" to i8*
  ret i8* %".22"
}

define i8* @"rawstr_char1"(i8* %".1", i64 %".2")
{
entry:
  %".4" = icmp eq i64 %".2", 1
  br i1 %".4", label %"fill", label %"copy"
fill:
  %".6" = load i8, i8* %".1"
  %".7" = zext i8 %".6" to i64
  %".8" = getelementptr [256 x i8*], [256 x i8*]* @"char1_pool", i64 0, i64 %".7"
  %".9" = load i8*, i8** %".8"
  %".10" = ptrtoint i8* %".9" to i64
  %".11" = icmp ne i64 %".10", 0
  br i1 %".11", label %"probe_hit", label %"hit"
hit:
  %".13" = call i8* @"malloc"(i64 2)
  store i8 %".6", i8* %".13"
  %".15" = getelementptr i8, i8* %".13", i64 1
  store i8 0, i8* %".15"
  %".17" = call i8* @"malloc"(i64 32)
  %".18" = bitcast i8* %".17" to {i64, i64, i8*, i64}*
  %".19" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".18", i32 0, i32 0
  store i64 1, i64* %".19"
  %".21" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".18", i32 0, i32 1
  store i64 -1, i64* %".21"
  %".23" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".18", i32 0, i32 2
  store i8* %".13", i8** %".23"
  %".25" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".18", i32 0, i32 3
  store i64 1, i64* %".25"
  %".27" = bitcast {i64, i64, i8*, i64}* %".18" to i8*
  store i8* %".27", i8** %".8"
  br label %"probe_hit"
copy:
  %".32" = call i8* @"rawstr_new_copy"(i8* %".1", i64 %".2")
  ret i8* %".32"
probe_hit:
  %".30" = phi  i8* [%".9", %"fill"], [%".27", %"hit"]
  ret i8* %".30"
}

@"cpoff_tab" = global [1024 x {i8*, i64, i64, i8*}] zeroinitializer
define i64 @"rawstr_cp_off_at"(i8* %".1", i64 %".2")
{
cpo_entry:
  %".4" = bitcast i8* %".1" to {i64, i64, i8*, i64}*
  %".5" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".4", i32 0, i32 0
  %".6" = load i64, i64* %".5"
  %".7" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".4", i32 0, i32 3
  %".8" = load i64, i64* %".7"
  %".9" = icmp eq i64 %".6", %".8"
  br i1 %".9", label %"cpo_fast", label %"cpo_hash"
cpo_fast:
  ret i64 %".2"
cpo_hash:
  %".12" = ptrtoint i8* %".1" to i64
  %".13" = lshr i64 %".12", 4
  %".14" = lshr i64 %".12", 18
  %".15" = xor i64 %".13", %".14"
  %".16" = and i64 %".15", 1023
  %"cpo_base" = alloca i64
  %"cpo_try" = alloca i64
  store i64 %".16", i64* %"cpo_base"
  store i64 0, i64* %"cpo_try"
  br label %"cpo_cond"
cpo_cond:
  %".20" = load i64, i64* %"cpo_try"
  %".21" = icmp slt i64 %".20", 8
  br i1 %".21", label %"cpo_body", label %"cpo_build"
cpo_body:
  %".23" = load i64, i64* %"cpo_base"
  %".24" = add i64 %".23", %".20"
  %".25" = and i64 %".24", 1023
  %".26" = trunc i64 %".25" to i32
  %".27" = getelementptr [1024 x {i8*, i64, i64, i8*}], [1024 x {i8*, i64, i64, i8*}]* @"cpoff_tab", i32 0, i32 %".26"
  %".28" = getelementptr {i8*, i64, i64, i8*}, {i8*, i64, i64, i8*}* %".27", i32 0, i32 0
  %".29" = load i8*, i8** %".28"
  %".30" = icmp eq i8* %".29", null
  %".31" = icmp eq i8* %".29", %".1"
  br i1 %".31", label %"cpo_valid", label %"cpo_chknull"
cpo_chknull:
  br i1 %".30", label %"cpo_build", label %"cpo_adv"
cpo_valid:
  %".34" = getelementptr {i8*, i64, i64, i8*}, {i8*, i64, i64, i8*}* %".27", i32 0, i32 1
  %".35" = load i64, i64* %".34"
  %".36" = getelementptr {i8*, i64, i64, i8*}, {i8*, i64, i64, i8*}* %".27", i32 0, i32 2
  %".37" = load i64, i64* %".36"
  %".38" = icmp eq i64 %".35", %".6"
  %".39" = icmp eq i64 %".37", %".8"
  %".40" = and i1 %".38", %".39"
  br i1 %".40", label %"cpo_load", label %"cpo_build"
cpo_load:
  %".42" = getelementptr {i8*, i64, i64, i8*}, {i8*, i64, i64, i8*}* %".27", i32 0, i32 3
  %".43" = load i8*, i8** %".42"
  %".44" = bitcast i8* %".43" to i64*
  %".45" = getelementptr i64, i64* %".44", i64 %".2"
  %".46" = load i64, i64* %".45"
  ret i64 %".46"
cpo_adv:
  %".48" = add i64 %".20", 1
  store i64 %".48", i64* %"cpo_try"
  br label %"cpo_cond"
cpo_build:
  %".51" = add i64 %".8", 1
  %".52" = mul i64 %".51", 8
  %".53" = call i8* @"malloc"(i64 %".52")
  %"cpo_wi" = alloca i64
  %"cpo_wo" = alloca i64
  store i64 0, i64* %"cpo_wi"
  store i64 0, i64* %"cpo_wo"
  %".56" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".4", i32 0, i32 2
  %".57" = load i8*, i8** %".56"
  br label %"cpo_wcond"
cpo_wcond:
  %".59" = load i64, i64* %"cpo_wo"
  %".60" = icmp slt i64 %".59", %".6"
  br i1 %".60", label %"cpo_wbody", label %"cpo_wdone"
cpo_wbody:
  %".62" = getelementptr i8, i8* %".57", i64 %".59"
  %".63" = load i8, i8* %".62"
  %".64" = and i8 %".63", 192
  %".65" = icmp ne i8 %".64", 128
  br i1 %".65", label %"cpo_wstore", label %"cpo_wadv"
cpo_wstore:
  %".67" = bitcast i8* %".53" to i64*
  %".68" = load i64, i64* %"cpo_wi"
  %".69" = getelementptr i64, i64* %".67", i64 %".68"
  store i64 %".59", i64* %".69"
  %".71" = load i64, i64* %"cpo_wi"
  %".72" = add i64 %".71", 1
  store i64 %".72", i64* %"cpo_wi"
  br label %"cpo_wadv"
cpo_wadv:
  %".75" = add i64 %".59", 1
  store i64 %".75", i64* %"cpo_wo"
  br label %"cpo_wcond"
cpo_wdone:
  %".78" = bitcast i8* %".53" to i64*
  %".79" = load i64, i64* %"cpo_wi"
  %".80" = getelementptr i64, i64* %".78", i64 %".79"
  store i64 %".59", i64* %".80"
  br label %"cpo_insert"
cpo_insert:
  %".83" = load i64, i64* %"cpo_base"
  %".84" = trunc i64 %".83" to i32
  %".85" = getelementptr [1024 x {i8*, i64, i64, i8*}], [1024 x {i8*, i64, i64, i8*}]* @"cpoff_tab", i32 0, i32 %".84"
  %".86" = getelementptr {i8*, i64, i64, i8*}, {i8*, i64, i64, i8*}* %".85", i32 0, i32 0
  store i8* %".1", i8** %".86"
  %".88" = getelementptr {i8*, i64, i64, i8*}, {i8*, i64, i64, i8*}* %".85", i32 0, i32 1
  store i64 %".6", i64* %".88"
  %".90" = getelementptr {i8*, i64, i64, i8*}, {i8*, i64, i64, i8*}* %".85", i32 0, i32 2
  store i64 %".8", i64* %".90"
  %".92" = getelementptr {i8*, i64, i64, i8*}, {i8*, i64, i64, i8*}* %".85", i32 0, i32 3
  store i8* %".53", i8** %".92"
  %".94" = bitcast i8* %".53" to i64*
  %".95" = getelementptr i64, i64* %".94", i64 %".2"
  %".96" = load i64, i64* %".95"
  ret i64 %".96"
}

define void @"cpoff_purge"(i8* %".1")
{
cpp_entry:
  %".3" = ptrtoint i8* %".1" to i64
  %".4" = lshr i64 %".3", 4
  %".5" = lshr i64 %".3", 18
  %".6" = xor i64 %".4", %".5"
  %".7" = and i64 %".6", 1023
  %"cpp_base" = alloca i64
  %"cpp_try" = alloca i64
  store i64 %".7", i64* %"cpp_base"
  store i64 0, i64* %"cpp_try"
  br label %"cpp_cond"
cpp_cond:
  %".11" = load i64, i64* %"cpp_try"
  %".12" = icmp slt i64 %".11", 8
  br i1 %".12", label %"cpp_body", label %"cpp_done"
cpp_body:
  %".14" = load i64, i64* %"cpp_base"
  %".15" = add i64 %".14", %".11"
  %".16" = and i64 %".15", 1023
  %".17" = trunc i64 %".16" to i32
  %".18" = getelementptr [1024 x {i8*, i64, i64, i8*}], [1024 x {i8*, i64, i64, i8*}]* @"cpoff_tab", i32 0, i32 %".17"
  %".19" = getelementptr {i8*, i64, i64, i8*}, {i8*, i64, i64, i8*}* %".18", i32 0, i32 0
  %".20" = load i8*, i8** %".19"
  %".21" = icmp eq i8* %".20", %".1"
  br i1 %".21", label %"cpp_hit", label %"cpp_adv"
cpp_hit:
  %".23" = getelementptr {i8*, i64, i64, i8*}, {i8*, i64, i64, i8*}* %".18", i32 0, i32 0
  store i8* null, i8** %".23"
  br label %"cpp_done"
cpp_adv:
  %".26" = add i64 %".11", 1
  store i64 %".26", i64* %"cpp_try"
  br label %"cpp_cond"
cpp_done:
  ret void
}

define void @"rawstr_free"(i8* %".1")
{
entry:
  %".3" = ptrtoint i8* %".1" to i64
  %".4" = icmp eq i64 %".3", 0
  br i1 %".4", label %"free_done", label %"do_free"
do_free:
  %".6" = bitcast i8* %".1" to {i64, i64, i8*, i64}*
  %".7" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".6", i32 0, i32 1
  %".8" = load i64, i64* %".7"
  %".9" = icmp slt i64 %".8", 0
  br i1 %".9", label %"free_done", label %"real_free"
free_done:
  ret void
real_free:
  call void @"cpoff_purge"(i8* %".1")
  %".12" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".6", i32 0, i32 2
  %".13" = load i8*, i8** %".12"
  call void @"free"(i8* %".13")
  call void @"free"(i8* %".1")
  br label %"free_done"
}

define i8* @"rawstr_concat"(i8* %".1", i8* %".2")
{
entry:
  %".4" = bitcast i8* %".1" to {i64, i64, i8*, i64}*
  %".5" = bitcast i8* %".2" to {i64, i64, i8*, i64}*
  %".6" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".4", i32 0, i32 0
  %".7" = load i64, i64* %".6"
  %".8" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".5", i32 0, i32 0
  %".9" = load i64, i64* %".8"
  %".10" = add i64 %".7", %".9"
  %".11" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".4", i32 0, i32 3
  %".12" = load i64, i64* %".11"
  %".13" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".5", i32 0, i32 3
  %".14" = load i64, i64* %".13"
  %".15" = add i64 %".12", %".14"
  %".16" = call i8* @"malloc"(i64 %".10")
  %".17" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".4", i32 0, i32 2
  %".18" = load i8*, i8** %".17"
  call void @"llvm.memcpy.p0i8.p0i8.i64"(i8* %".16", i8* %".18", i64 %".7", i1 0)
  %".20" = getelementptr i8, i8* %".16", i64 %".7"
  %".21" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".5", i32 0, i32 2
  %".22" = load i8*, i8** %".21"
  call void @"llvm.memcpy.p0i8.p0i8.i64"(i8* %".20", i8* %".22", i64 %".9", i1 0)
  %".24" = call i8* @"malloc"(i64 32)
  %".25" = bitcast i8* %".24" to {i64, i64, i8*, i64}*
  %".26" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".25", i32 0, i32 0
  store i64 %".10", i64* %".26"
  %".28" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".25", i32 0, i32 1
  store i64 %".10", i64* %".28"
  %".30" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".25", i32 0, i32 2
  store i8* %".16", i8** %".30"
  %".32" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".25", i32 0, i32 3
  store i64 %".15", i64* %".32"
  %".34" = bitcast {i64, i64, i8*, i64}* %".25" to i8*
  ret i8* %".34"
}

define i8* @"rawstr_repeat"(i8* %".1", i64 %".2")
{
entry:
  %".4" = bitcast i8* %".1" to {i64, i64, i8*, i64}*
  %".5" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".4", i32 0, i32 0
  %".6" = load i64, i64* %".5"
  %".7" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".4", i32 0, i32 3
  %".8" = load i64, i64* %".7"
  %".9" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".4", i32 0, i32 2
  %".10" = load i8*, i8** %".9"
  %".11" = icmp slt i64 %".2", 0
  %".12" = select  i1 %".11", i64 0, i64 %".2"
  %".13" = icmp eq i64 %".6", 0
  %".14" = select  i1 %".13", i64 0, i64 %".12"
  %".15" = mul i64 %".6", %".14"
  %".16" = mul i64 %".8", %".14"
  %".17" = call i8* @"malloc"(i64 %".15")
  %"rrep_i" = alloca i64
  store i64 0, i64* %"rrep_i"
  br label %"cond"
cond:
  %".20" = load i64, i64* %"rrep_i"
  %".21" = icmp slt i64 %".20", %".14"
  br i1 %".21", label %"body", label %"done"
body:
  %".23" = mul i64 %".20", %".6"
  %".24" = getelementptr i8, i8* %".17", i64 %".23"
  call void @"llvm.memcpy.p0i8.p0i8.i64"(i8* %".24", i8* %".10", i64 %".6", i1 0)
  %".26" = add i64 %".20", 1
  store i64 %".26", i64* %"rrep_i"
  br label %"cond"
done:
  %".29" = call i8* @"malloc"(i64 32)
  %".30" = bitcast i8* %".29" to {i64, i64, i8*, i64}*
  %".31" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".30", i32 0, i32 0
  store i64 %".15", i64* %".31"
  %".33" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".30", i32 0, i32 1
  store i64 %".15", i64* %".33"
  %".35" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".30", i32 0, i32 2
  store i8* %".17", i8** %".35"
  %".37" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".30", i32 0, i32 3
  store i64 %".16", i64* %".37"
  %".39" = bitcast {i64, i64, i8*, i64}* %".30" to i8*
  ret i8* %".39"
}

define i8* @"rawstr_append"(i8* %".1", i8* %".2", i64 %".3")
{
entry:
  %".5" = bitcast i8* %".1" to {i64, i64, i8*, i64}*
  %"app_stale" = alloca i8*
  store i8* null, i8** %"app_stale"
  %".7" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".5", i32 0, i32 0
  %".8" = load i64, i64* %".7"
  %".9" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".5", i32 0, i32 1
  %".10" = load i64, i64* %".9"
  %".11" = icmp slt i64 %".10", 0
  br i1 %".11", label %"copy_on_write", label %"owned"
copy_on_write:
  %".13" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".5", i32 0, i32 2
  %".14" = load i8*, i8** %".13"
  %".15" = add i64 %".8", %".3"
  %".16" = call i8* @"malloc"(i64 %".15")
  call void @"llvm.memcpy.p0i8.p0i8.i64"(i8* %".16", i8* %".14", i64 %".8", i1 0)
  %".18" = getelementptr i8, i8* %".16", i64 %".8"
  call void @"llvm.memcpy.p0i8.p0i8.i64"(i8* %".18", i8* %".2", i64 %".3", i1 0)
  %".20" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".5", i32 0, i32 3
  %".21" = load i64, i64* %".20"
  %".22" = call i64 @"rawutf8_cp_count"(i8* %".2", i64 %".3")
  %".23" = add i64 %".21", %".22"
  %".24" = call i8* @"malloc"(i64 32)
  %".25" = bitcast i8* %".24" to {i64, i64, i8*, i64}*
  %".26" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".25", i32 0, i32 0
  store i64 %".15", i64* %".26"
  %".28" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".25", i32 0, i32 1
  store i64 %".15", i64* %".28"
  %".30" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".25", i32 0, i32 2
  store i8* %".16", i8** %".30"
  %".32" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".25", i32 0, i32 3
  store i64 %".23", i64* %".32"
  %".34" = bitcast {i64, i64, i8*, i64}* %".25" to i8*
  ret i8* %".34"
owned:
  %".36" = add i64 %".8", %".3"
  %".37" = icmp sgt i64 %".36", %".10"
  br i1 %".37", label %"grow", label %"do_append"
grow:
  %".39" = mul i64 %".10", 2
  %".40" = icmp sge i64 %".39", %".36"
  %".41" = select  i1 %".40", i64 %".39", i64 %".36"
  %".42" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".5", i32 0, i32 2
  %".43" = load i8*, i8** %".42"
  %".44" = ptrtoint i8* %".43" to i64
  %".45" = ptrtoint i8* %".2" to i64
  %".46" = icmp sge i64 %".45", %".44"
  %".47" = add i64 %".44", %".10"
  %".48" = icmp slt i64 %".45", %".47"
  %".49" = and i1 %".46", %".48"
  br i1 %".49", label %"grow_move", label %"grow_realloc"
grow_move:
  %".51" = call i8* @"malloc"(i64 %".41")
  call void @"llvm.memcpy.p0i8.p0i8.i64"(i8* %".51", i8* %".43", i64 %".8", i1 0)
  %".53" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".5", i32 0, i32 1
  store i64 %".41", i64* %".53"
  %".55" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".5", i32 0, i32 2
  store i8* %".51", i8** %".55"
  store i8* %".43", i8** %"app_stale"
  br label %"do_append"
grow_realloc:
  %".59" = call i8* @"realloc"(i8* %".43", i64 %".41")
  %".60" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".5", i32 0, i32 1
  store i64 %".41", i64* %".60"
  %".62" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".5", i32 0, i32 2
  store i8* %".59", i8** %".62"
  br label %"do_append"
do_append:
  %".65" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".5", i32 0, i32 2
  %".66" = load i8*, i8** %".65"
  %".67" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".5", i32 0, i32 0
  %".68" = load i64, i64* %".67"
  %".69" = getelementptr i8, i8* %".66", i64 %".68"
  call void @"llvm.memcpy.p0i8.p0i8.i64"(i8* %".69", i8* %".2", i64 %".3", i1 0)
  %".71" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".5", i32 0, i32 0
  store i64 %".36", i64* %".71"
  %".73" = call i64 @"rawutf8_cp_count"(i8* %".2", i64 %".3")
  %".74" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".5", i32 0, i32 3
  %".75" = load i64, i64* %".74"
  %".76" = add i64 %".75", %".73"
  %".77" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".5", i32 0, i32 3
  store i64 %".76", i64* %".77"
  %".79" = load i8*, i8** %"app_stale"
  %".80" = icmp eq i8* %".79", null
  br i1 %".80", label %"append_done", label %"free_moved"
free_moved:
  call void @"free"(i8* %".79")
  br label %"append_done"
append_done:
  ret i8* %".1"
}

define i1 @"rawstr_eq"(i8* %".1", i8* %".2")
{
entry:
  %".4" = bitcast i8* %".1" to {i64, i64, i8*, i64}*
  %".5" = bitcast i8* %".2" to {i64, i64, i8*, i64}*
  %".6" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".4", i32 0, i32 0
  %".7" = load i64, i64* %".6"
  %".8" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".5", i32 0, i32 0
  %".9" = load i64, i64* %".8"
  %".10" = icmp eq i64 %".7", %".9"
  br i1 %".10", label %"len_ok", label %"eq_out"
len_ok:
  %".12" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".4", i32 0, i32 2
  %".13" = load i8*, i8** %".12"
  %".14" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".5", i32 0, i32 2
  %".15" = load i8*, i8** %".14"
  %".16" = call i32 @"memcmp"(i8* %".13", i8* %".15", i64 %".7")
  %".17" = icmp eq i32 %".16", 0
  br label %"eq_out"
eq_out:
  %".19" = phi  i1 [0, %"entry"], [%".17", %"len_ok"]
  ret i1 %".19"
}

define i64 @"rawstr_cmp"(i8* %".1", i8* %".2")
{
entry:
  %".4" = bitcast i8* %".1" to {i64, i64, i8*, i64}*
  %".5" = bitcast i8* %".2" to {i64, i64, i8*, i64}*
  %".6" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".4", i32 0, i32 0
  %".7" = load i64, i64* %".6"
  %".8" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".5", i32 0, i32 0
  %".9" = load i64, i64* %".8"
  %".10" = icmp slt i64 %".7", %".9"
  %".11" = select  i1 %".10", i64 %".7", i64 %".9"
  %".12" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".4", i32 0, i32 2
  %".13" = load i8*, i8** %".12"
  %".14" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".5", i32 0, i32 2
  %".15" = load i8*, i8** %".14"
  %".16" = call i32 @"memcmp"(i8* %".13", i8* %".15", i64 %".11")
  %".17" = sext i32 %".16" to i64
  %".18" = icmp eq i64 %".17", 0
  %".19" = sub i64 %".7", %".9"
  %".20" = select  i1 %".18", i64 %".19", i64 %".17"
  ret i64 %".20"
}

define i1 @"rawstr_eq_cstr"(i8* %".1", i8* %".2", i64 %".3")
{
entry:
  %".5" = bitcast i8* %".1" to {i64, i64, i8*, i64}*
  %".6" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".5", i32 0, i32 0
  %".7" = load i64, i64* %".6"
  %".8" = icmp eq i64 %".7", %".3"
  br i1 %".8", label %"eq_bytes", label %"eq_out"
eq_bytes:
  %".10" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".5", i32 0, i32 2
  %".11" = load i8*, i8** %".10"
  %".12" = call i32 @"memcmp"(i8* %".11", i8* %".2", i64 %".3")
  %".13" = icmp eq i32 %".12", 0
  br label %"eq_out"
eq_out:
  %".15" = phi  i1 [0, %"entry"], [%".13", %"eq_bytes"]
  ret i1 %".15"
}

define i64 @"rawstr_cmp_cstr"(i8* %".1", i8* %".2", i64 %".3")
{
entry:
  %".5" = bitcast i8* %".1" to {i64, i64, i8*, i64}*
  %".6" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".5", i32 0, i32 0
  %".7" = load i64, i64* %".6"
  %".8" = icmp slt i64 %".7", %".3"
  %".9" = select  i1 %".8", i64 %".7", i64 %".3"
  %".10" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".5", i32 0, i32 2
  %".11" = load i8*, i8** %".10"
  %".12" = call i32 @"memcmp"(i8* %".11", i8* %".2", i64 %".9")
  %".13" = sext i32 %".12" to i64
  %".14" = icmp eq i64 %".13", 0
  %".15" = sub i64 %".7", %".3"
  %".16" = select  i1 %".14", i64 %".15", i64 %".13"
  ret i64 %".16"
}

define i1 @"rawstr_at_eq_cstr"(i8* %".1", i64 %".2", i8* %".3", i64 %".4")
{
entry:
  %".6" = bitcast i8* %".1" to {i64, i64, i8*, i64}*
  %".7" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".6", i32 0, i32 3
  %".8" = load i64, i64* %".7"
  %".9" = icmp slt i64 %".2", 0
  %".10" = add i64 %".2", %".8"
  %".11" = select  i1 %".9", i64 %".10", i64 %".2"
  %".12" = icmp sge i64 %".11", 0
  %".13" = icmp slt i64 %".11", %".8"
  %".14" = and i1 %".12", %".13"
  br i1 %".14", label %"ok", label %"index_error"
ok:
  %".19" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".6", i32 0, i32 2
  %".20" = load i8*, i8** %".19"
  %".21" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".6", i32 0, i32 0
  %".22" = load i64, i64* %".21"
  %".23" = icmp eq i64 %".22", %".8"
  br i1 %".23", label %"ascii", label %"walk"
index_error:
  %".16" = getelementptr [38 x i8], [38 x i8]* @"str.IndexError_3a_20string_20index_20out_20of_20range", i32 0, i32 0
  call void @"silu_panic"(i8* %".16")
  unreachable
ascii:
  br label %"join"
walk:
  %".26" = call i64 @"rawstr_cp_off_at"(i8* %".1", i64 %".11")
  br label %"join"
join:
  %".28" = phi  i64 [%".11", %"ascii"], [%".26", %"walk"]
  %".29" = getelementptr i8, i8* %".20", i64 %".28"
  %".30" = load i8, i8* %".29"
  %".31" = and i8 %".30", 224
  %".32" = icmp eq i8 %".31", 192
  %".33" = and i8 %".30", 240
  %".34" = icmp eq i8 %".33", 224
  %".35" = and i8 %".30", 248
  %".36" = icmp eq i8 %".35", 240
  %".37" = select  i1 %".36", i64 4, i64 1
  %".38" = select  i1 %".34", i64 3, i64 %".37"
  %".39" = select  i1 %".32", i64 2, i64 %".38"
  %".40" = select  i1 %".23", i64 1, i64 %".39"
  %".41" = icmp eq i64 %".40", %".4"
  br i1 %".41", label %"cmp", label %"neq"
cmp:
  %".43" = getelementptr i8, i8* %".20", i64 %".28"
  %".44" = call i32 @"memcmp"(i8* %".43", i8* %".3", i64 %".4")
  %".45" = icmp eq i32 %".44", 0
  ret i1 %".45"
neq:
  ret i1 0
}

define i64 @"rawstr_at_cmp_cstr"(i8* %".1", i64 %".2", i8* %".3", i64 %".4")
{
entry:
  %".6" = bitcast i8* %".1" to {i64, i64, i8*, i64}*
  %".7" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".6", i32 0, i32 3
  %".8" = load i64, i64* %".7"
  %".9" = icmp slt i64 %".2", 0
  %".10" = add i64 %".2", %".8"
  %".11" = select  i1 %".9", i64 %".10", i64 %".2"
  %".12" = icmp sge i64 %".11", 0
  %".13" = icmp slt i64 %".11", %".8"
  %".14" = and i1 %".12", %".13"
  br i1 %".14", label %"ok", label %"index_error"
ok:
  %".19" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".6", i32 0, i32 2
  %".20" = load i8*, i8** %".19"
  %".21" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".6", i32 0, i32 0
  %".22" = load i64, i64* %".21"
  %".23" = icmp eq i64 %".22", %".8"
  br i1 %".23", label %"ascii", label %"walk"
index_error:
  %".16" = getelementptr [38 x i8], [38 x i8]* @"str.IndexError_3a_20string_20index_20out_20of_20range", i32 0, i32 0
  call void @"silu_panic"(i8* %".16")
  unreachable
ascii:
  br label %"join"
walk:
  %".26" = call i64 @"rawstr_cp_off_at"(i8* %".1", i64 %".11")
  br label %"join"
join:
  %".28" = phi  i64 [%".11", %"ascii"], [%".26", %"walk"]
  %".29" = getelementptr i8, i8* %".20", i64 %".28"
  %".30" = load i8, i8* %".29"
  %".31" = and i8 %".30", 224
  %".32" = icmp eq i8 %".31", 192
  %".33" = and i8 %".30", 240
  %".34" = icmp eq i8 %".33", 224
  %".35" = and i8 %".30", 248
  %".36" = icmp eq i8 %".35", 240
  %".37" = select  i1 %".36", i64 4, i64 1
  %".38" = select  i1 %".34", i64 3, i64 %".37"
  %".39" = select  i1 %".32", i64 2, i64 %".38"
  %".40" = select  i1 %".23", i64 1, i64 %".39"
  %".41" = icmp slt i64 %".40", %".4"
  %".42" = select  i1 %".41", i64 %".40", i64 %".4"
  %".43" = getelementptr i8, i8* %".20", i64 %".28"
  %".44" = call i32 @"memcmp"(i8* %".43", i8* %".3", i64 %".42")
  %".45" = sext i32 %".44" to i64
  %".46" = icmp eq i64 %".45", 0
  %".47" = sub i64 %".40", %".4"
  %".48" = select  i1 %".46", i64 %".47", i64 %".45"
  ret i64 %".48"
}

define i8* @"rawstr_slice"(i8* %".1", i64 %".2", i64 %".3")
{
entry:
  %".5" = bitcast i8* %".1" to {i64, i64, i8*, i64}*
  %".6" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".5", i32 0, i32 3
  %".7" = load i64, i64* %".6"
  %".8" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".5", i32 0, i32 2
  %".9" = load i8*, i8** %".8"
  %".10" = icmp slt i64 %".2", 0
  %".11" = add i64 %".2", %".7"
  %".12" = select  i1 %".10", i64 %".11", i64 %".2"
  %".13" = icmp slt i64 %".12", 0
  %".14" = select  i1 %".13", i64 0, i64 %".12"
  %".15" = icmp sgt i64 %".14", %".7"
  %".16" = select  i1 %".15", i64 %".7", i64 %".14"
  %".17" = icmp slt i64 %".3", 0
  %".18" = add i64 %".3", %".7"
  %".19" = select  i1 %".17", i64 %".18", i64 %".3"
  %".20" = icmp slt i64 %".19", 0
  %".21" = select  i1 %".20", i64 0, i64 %".19"
  %".22" = icmp sgt i64 %".21", %".7"
  %".23" = select  i1 %".22", i64 %".7", i64 %".21"
  %".24" = sub i64 %".23", %".16"
  %".25" = icmp sgt i64 %".24", 0
  %".26" = select  i1 %".25", i64 %".24", i64 0
  %".27" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".5", i32 0, i32 0
  %".28" = load i64, i64* %".27"
  %".29" = icmp eq i64 %".28", %".7"
  br i1 %".29", label %"ascii", label %"walk"
ascii:
  br label %"join"
walk:
  %".32" = call i64 @"rawstr_cp_off_at"(i8* %".1", i64 %".16")
  %".33" = call i64 @"rawstr_cp_off_at"(i8* %".1", i64 %".23")
  br label %"join"
join:
  %".35" = phi  i64 [%".16", %"ascii"], [%".32", %"walk"]
  %".36" = phi  i64 [%".23", %"ascii"], [%".33", %"walk"]
  %".37" = sub i64 %".36", %".35"
  %".38" = icmp sgt i64 %".26", 0
  %".39" = select  i1 %".38", i64 %".37", i64 0
  %".40" = icmp sgt i64 %".39", 0
  %".41" = select  i1 %".40", i64 %".39", i64 1
  %".42" = call i8* @"malloc"(i64 %".41")
  %".43" = getelementptr i8, i8* %".9", i64 %".35"
  call void @"llvm.memcpy.p0i8.p0i8.i64"(i8* %".42", i8* %".43", i64 %".39", i1 0)
  %".45" = call i8* @"malloc"(i64 32)
  %".46" = bitcast i8* %".45" to {i64, i64, i8*, i64}*
  %".47" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".46", i32 0, i32 0
  store i64 %".39", i64* %".47"
  %".49" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".46", i32 0, i32 1
  store i64 %".39", i64* %".49"
  %".51" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".46", i32 0, i32 2
  store i8* %".42", i8** %".51"
  %".53" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".46", i32 0, i32 3
  store i64 %".26", i64* %".53"
  %".55" = bitcast {i64, i64, i8*, i64}* %".46" to i8*
  ret i8* %".55"
}

define {i8*, i64} @"rawstr_slice_parts"(i8* %".1", i64 %".2", i64 %".3")
{
entry:
  %".5" = bitcast i8* %".1" to {i64, i64, i8*, i64}*
  %".6" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".5", i32 0, i32 3
  %".7" = load i64, i64* %".6"
  %".8" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".5", i32 0, i32 2
  %".9" = load i8*, i8** %".8"
  %".10" = icmp slt i64 %".2", 0
  %".11" = add i64 %".2", %".7"
  %".12" = select  i1 %".10", i64 %".11", i64 %".2"
  %".13" = icmp slt i64 %".12", 0
  %".14" = select  i1 %".13", i64 0, i64 %".12"
  %".15" = icmp sgt i64 %".14", %".7"
  %".16" = select  i1 %".15", i64 %".7", i64 %".14"
  %".17" = icmp slt i64 %".3", 0
  %".18" = add i64 %".3", %".7"
  %".19" = select  i1 %".17", i64 %".18", i64 %".3"
  %".20" = icmp slt i64 %".19", 0
  %".21" = select  i1 %".20", i64 0, i64 %".19"
  %".22" = icmp sgt i64 %".21", %".7"
  %".23" = select  i1 %".22", i64 %".7", i64 %".21"
  %".24" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".5", i32 0, i32 0
  %".25" = load i64, i64* %".24"
  %".26" = icmp eq i64 %".25", %".7"
  br i1 %".26", label %"ascii", label %"walk"
ascii:
  br label %"join"
walk:
  %".29" = call i64 @"rawstr_cp_off_at"(i8* %".1", i64 %".16")
  %".30" = call i64 @"rawstr_cp_off_at"(i8* %".1", i64 %".23")
  br label %"join"
join:
  %".32" = phi  i64 [%".16", %"ascii"], [%".29", %"walk"]
  %".33" = phi  i64 [%".23", %"ascii"], [%".30", %"walk"]
  %".34" = sub i64 %".23", %".16"
  %".35" = icmp sgt i64 %".34", 0
  %".36" = sub i64 %".33", %".32"
  %".37" = select  i1 %".35", i64 %".36", i64 0
  %".38" = getelementptr i8, i8* %".9", i64 %".32"
  %".39" = select  i1 %".35", i8* %".38", i8* %".9"
  %".40" = insertvalue {i8*, i64} undef, i8* %".39", 0
  %".41" = insertvalue {i8*, i64} %".40", i64 %".37", 1
  ret {i8*, i64} %".41"
}

define i1 @"rawstr_contains"(i8* %".1", i8* %".2")
{
entry:
  %".4" = bitcast i8* %".1" to {i64, i64, i8*, i64}*
  %".5" = bitcast i8* %".2" to {i64, i64, i8*, i64}*
  %".6" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".4", i32 0, i32 0
  %".7" = load i64, i64* %".6"
  %".8" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".5", i32 0, i32 0
  %".9" = load i64, i64* %".8"
  %".10" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".4", i32 0, i32 2
  %".11" = load i8*, i8** %".10"
  %".12" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".5", i32 0, i32 2
  %".13" = load i8*, i8** %".12"
  %"rsc_i" = alloca i64
  store i64 0, i64* %"rsc_i"
  %".15" = icmp eq i64 %".9", 0
  br i1 %".15", label %"contains_hit", label %"len_check"
len_check:
  %".17" = icmp sgt i64 %".9", %".7"
  br i1 %".17", label %"contains_miss", label %"contains_cond"
contains_cond:
  %".19" = load i64, i64* %"rsc_i"
  %".20" = sub i64 %".7", %".9"
  %".21" = icmp sle i64 %".19", %".20"
  br i1 %".21", label %"contains_body", label %"contains_miss"
contains_body:
  %".23" = getelementptr i8, i8* %".11", i64 %".19"
  %".24" = call i32 @"memcmp"(i8* %".23", i8* %".13", i64 %".9")
  %".25" = icmp eq i32 %".24", 0
  br i1 %".25", label %"contains_hit", label %"contains_step"
contains_step:
  %".27" = add i64 %".19", 1
  store i64 %".27", i64* %"rsc_i"
  br label %"contains_cond"
contains_hit:
  ret i1 1
contains_miss:
  ret i1 0
}

define i1 @"rawdict_has"(i8* %".1", i64 %".2")
{
entry:
  %".4" = bitcast i8* %".1" to {i64, i64, i64, i64, i64*, i64*, i64*}*
  %".5" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".4", i32 0, i32 3
  %".6" = load i64, i64* %".5"
  %"rdh_slot" = alloca i64
  %".7" = and i64 %".2", %".6"
  store i64 %".7", i64* %"rdh_slot"
  br label %"probe_test"
probe_test:
  %".10" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".4", i32 0, i32 4
  %".11" = load i64*, i64** %".10"
  %".12" = load i64, i64* %"rdh_slot"
  %".13" = getelementptr i64, i64* %".11", i64 %".12"
  %".14" = load i64, i64* %".13"
  %".15" = icmp eq i64 %".14", 0
  br i1 %".15", label %"missing", label %"probe_tomb"
probe_tomb:
  %".17" = icmp eq i64 %".14", -1
  br i1 %".17", label %"probe_step", label %"probe_match"
probe_match:
  %".19" = sub i64 %".14", 1
  %".20" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".4", i32 0, i32 5
  %".21" = load i64*, i64** %".20"
  %".22" = getelementptr i64, i64* %".21", i64 %".19"
  %".23" = load i64, i64* %".22"
  %".24" = icmp eq i64 %".23", %".2"
  br i1 %".24", label %"found", label %"probe_step"
found:
  ret i1 1
probe_step:
  %".27" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".4", i32 0, i32 3
  %".28" = load i64, i64* %".27"
  %".29" = add i64 %".12", 1
  %".30" = and i64 %".29", %".28"
  store i64 %".30", i64* %"rdh_slot"
  br label %"probe_test"
missing:
  ret i1 0
}

define i64 @"rawdict_get_or"(i8* %".1", i64 %".2", i64 %".3")
{
entry:
  %".5" = bitcast i8* %".1" to {i64, i64, i64, i64, i64*, i64*, i64*}*
  %".6" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".5", i32 0, i32 3
  %".7" = load i64, i64* %".6"
  %"probe_slot" = alloca i64
  %".8" = and i64 %".2", %".7"
  store i64 %".8", i64* %"probe_slot"
  br label %"probe_test"
probe_test:
  %".11" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".5", i32 0, i32 4
  %".12" = load i64*, i64** %".11"
  %".13" = load i64, i64* %"probe_slot"
  %".14" = getelementptr i64, i64* %".12", i64 %".13"
  %".15" = load i64, i64* %".14"
  %".16" = icmp eq i64 %".15", 0
  br i1 %".16", label %"miss", label %"probe_tomb"
probe_tomb:
  %".18" = icmp eq i64 %".15", -1
  br i1 %".18", label %"probe_step", label %"probe_match"
probe_match:
  %".20" = sub i64 %".15", 1
  %".21" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".5", i32 0, i32 5
  %".22" = load i64*, i64** %".21"
  %".23" = getelementptr i64, i64* %".22", i64 %".20"
  %".24" = load i64, i64* %".23"
  %".25" = icmp eq i64 %".24", %".2"
  br i1 %".25", label %"hit", label %"probe_step"
hit:
  %".27" = bitcast i8* %".1" to {i64, i64, i64, i64, i64*, i64*, i64*}*
  %".28" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".27", i32 0, i32 6
  %".29" = load i64*, i64** %".28"
  %".30" = getelementptr i64, i64* %".29", i64 %".20"
  %".31" = load i64, i64* %".30"
  ret i64 %".31"
probe_step:
  %".33" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".5", i32 0, i32 3
  %".34" = load i64, i64* %".33"
  %".35" = add i64 %".13", 1
  %".36" = and i64 %".35", %".34"
  store i64 %".36", i64* %"probe_slot"
  br label %"probe_test"
miss:
  ret i64 %".3"
}

define i64 @"rawdict_pop_or"(i8* %".1", i64 %".2", i64 %".3")
{
entry:
  %".5" = bitcast i8* %".1" to {i64, i64, i64, i64, i64*, i64*, i64*}*
  %".6" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".5", i32 0, i32 3
  %".7" = load i64, i64* %".6"
  %"probe_slot" = alloca i64
  %".8" = and i64 %".2", %".7"
  store i64 %".8", i64* %"probe_slot"
  br label %"probe_test"
probe_test:
  %".11" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".5", i32 0, i32 4
  %".12" = load i64*, i64** %".11"
  %".13" = load i64, i64* %"probe_slot"
  %".14" = getelementptr i64, i64* %".12", i64 %".13"
  %".15" = load i64, i64* %".14"
  %".16" = icmp eq i64 %".15", 0
  br i1 %".16", label %"miss", label %"probe_tomb"
probe_tomb:
  %".18" = icmp eq i64 %".15", -1
  br i1 %".18", label %"probe_step", label %"probe_match"
probe_match:
  %".20" = sub i64 %".15", 1
  %".21" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".5", i32 0, i32 5
  %".22" = load i64*, i64** %".21"
  %".23" = getelementptr i64, i64* %".22", i64 %".20"
  %".24" = load i64, i64* %".23"
  %".25" = icmp eq i64 %".24", %".2"
  br i1 %".25", label %"hit", label %"probe_step"
hit:
  %".27" = getelementptr i64, i64* %".12", i64 %".13"
  store i64 -1, i64* %".27"
  %".29" = bitcast i8* %".1" to {i64, i64, i64, i64, i64*, i64*, i64*}*
  %".30" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".29", i32 0, i32 0
  %".31" = load i64, i64* %".30"
  %".32" = sub i64 %".31", 1
  %".33" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".29", i32 0, i32 0
  store i64 %".32", i64* %".33"
  %".35" = bitcast i8* %".1" to {i64, i64, i64, i64, i64*, i64*, i64*}*
  %".36" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".35", i32 0, i32 6
  %".37" = load i64*, i64** %".36"
  %".38" = getelementptr i64, i64* %".37", i64 %".20"
  %".39" = load i64, i64* %".38"
  ret i64 %".39"
probe_step:
  %".41" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".5", i32 0, i32 3
  %".42" = load i64, i64* %".41"
  %".43" = add i64 %".13", 1
  %".44" = and i64 %".43", %".42"
  store i64 %".44", i64* %"probe_slot"
  br label %"probe_test"
miss:
  ret i64 %".3"
}

define i64 @"rawdict_setdefault"(i8* %".1", i64 %".2", i64 %".3")
{
entry:
  %".5" = bitcast i8* %".1" to {i64, i64, i64, i64, i64*, i64*, i64*}*
  %".6" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".5", i32 0, i32 3
  %".7" = load i64, i64* %".6"
  %"probe_slot" = alloca i64
  %".8" = and i64 %".2", %".7"
  store i64 %".8", i64* %"probe_slot"
  br label %"probe_test"
probe_test:
  %".11" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".5", i32 0, i32 4
  %".12" = load i64*, i64** %".11"
  %".13" = load i64, i64* %"probe_slot"
  %".14" = getelementptr i64, i64* %".12", i64 %".13"
  %".15" = load i64, i64* %".14"
  %".16" = icmp eq i64 %".15", 0
  br i1 %".16", label %"miss", label %"probe_tomb"
probe_tomb:
  %".18" = icmp eq i64 %".15", -1
  br i1 %".18", label %"probe_step", label %"probe_match"
probe_match:
  %".20" = sub i64 %".15", 1
  %".21" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".5", i32 0, i32 5
  %".22" = load i64*, i64** %".21"
  %".23" = getelementptr i64, i64* %".22", i64 %".20"
  %".24" = load i64, i64* %".23"
  %".25" = icmp eq i64 %".24", %".2"
  br i1 %".25", label %"hit", label %"probe_step"
hit:
  %".27" = bitcast i8* %".1" to {i64, i64, i64, i64, i64*, i64*, i64*}*
  %".28" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".27", i32 0, i32 6
  %".29" = load i64*, i64** %".28"
  %".30" = getelementptr i64, i64* %".29", i64 %".20"
  %".31" = load i64, i64* %".30"
  ret i64 %".31"
probe_step:
  %".33" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".5", i32 0, i32 3
  %".34" = load i64, i64* %".33"
  %".35" = add i64 %".13", 1
  %".36" = and i64 %".35", %".34"
  store i64 %".36", i64* %"probe_slot"
  br label %"probe_test"
miss:
  call void @"rawdict_set"(i8* %".1", i64 %".2", i64 %".3")
  ret i64 %".3"
}

define i8* @"rawdict_int_slotof"(i8* %".1", i64 %".2")
{
entry:
  %".4" = bitcast i8* %".1" to {i64, i64, i64, i64, i64*, i64*, i64*}*
  %".5" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".4", i32 0, i32 3
  %".6" = load i64, i64* %".5"
  %"probe_slot" = alloca i64
  %".7" = and i64 %".2", %".6"
  store i64 %".7", i64* %"probe_slot"
  br label %"probe_test"
probe_test:
  %".10" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".4", i32 0, i32 4
  %".11" = load i64*, i64** %".10"
  %".12" = load i64, i64* %"probe_slot"
  %".13" = getelementptr i64, i64* %".11", i64 %".12"
  %".14" = load i64, i64* %".13"
  %".15" = icmp eq i64 %".14", 0
  br i1 %".15", label %"miss", label %"probe_tomb"
probe_tomb:
  %".17" = icmp eq i64 %".14", -1
  br i1 %".17", label %"probe_step", label %"probe_match"
probe_match:
  %".19" = sub i64 %".14", 1
  %".20" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".4", i32 0, i32 5
  %".21" = load i64*, i64** %".20"
  %".22" = getelementptr i64, i64* %".21", i64 %".19"
  %".23" = load i64, i64* %".22"
  %".24" = icmp eq i64 %".23", %".2"
  br i1 %".24", label %"hit", label %"probe_step"
hit:
  %".26" = bitcast i8* %".1" to {i64, i64, i64, i64, i64*, i64*, i64*}*
  %".27" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".26", i32 0, i32 6
  %".28" = load i64*, i64** %".27"
  %".29" = getelementptr i64, i64* %".28", i64 %".19"
  %".30" = bitcast i64* %".29" to i8*
  ret i8* %".30"
probe_step:
  %".32" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".4", i32 0, i32 3
  %".33" = load i64, i64* %".32"
  %".34" = add i64 %".12", 1
  %".35" = and i64 %".34", %".33"
  store i64 %".35", i64* %"probe_slot"
  br label %"probe_test"
miss:
  %".38" = getelementptr [24 x i8], [24 x i8]* @"str.KeyError_3a_20key_20not_20found", i32 0, i32 0
  call void @"silu_panic"(i8* %".38")
  unreachable
}

define i8* @"rawdict_int_entry"(i8* %".1", i64 %".2", i64 %".3")
{
entry:
  %".5" = bitcast i8* %".1" to {i64, i64, i64, i64, i64*, i64*, i64*}*
  %".6" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".5", i32 0, i32 3
  %".7" = load i64, i64* %".6"
  %"probe_slot" = alloca i64
  %".8" = and i64 %".2", %".7"
  store i64 %".8", i64* %"probe_slot"
  br label %"probe_test"
probe_test:
  %".11" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".5", i32 0, i32 4
  %".12" = load i64*, i64** %".11"
  %".13" = load i64, i64* %"probe_slot"
  %".14" = getelementptr i64, i64* %".12", i64 %".13"
  %".15" = load i64, i64* %".14"
  %".16" = icmp eq i64 %".15", 0
  br i1 %".16", label %"miss", label %"probe_tomb"
probe_tomb:
  %".18" = icmp eq i64 %".15", -1
  br i1 %".18", label %"probe_step", label %"probe_match"
probe_match:
  %".20" = sub i64 %".15", 1
  %".21" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".5", i32 0, i32 5
  %".22" = load i64*, i64** %".21"
  %".23" = getelementptr i64, i64* %".22", i64 %".20"
  %".24" = load i64, i64* %".23"
  %".25" = icmp eq i64 %".24", %".2"
  br i1 %".25", label %"hit", label %"probe_step"
hit:
  %".27" = bitcast i8* %".1" to {i64, i64, i64, i64, i64*, i64*, i64*}*
  %".28" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".27", i32 0, i32 6
  %".29" = load i64*, i64** %".28"
  %".30" = getelementptr i64, i64* %".29", i64 %".20"
  %".31" = bitcast i64* %".30" to i8*
  ret i8* %".31"
probe_step:
  %".33" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".5", i32 0, i32 3
  %".34" = load i64, i64* %".33"
  %".35" = add i64 %".13", 1
  %".36" = and i64 %".35", %".34"
  store i64 %".36", i64* %"probe_slot"
  br label %"probe_test"
miss:
  call void @"rawdict_set"(i8* %".1", i64 %".2", i64 %".3")
  %".40" = call i8* @"rawdict_int_slotof"(i8* %".1", i64 %".2")
  ret i8* %".40"
}

define void @"rawdict_clear"(i8* %".1")
{
entry:
  %".3" = bitcast i8* %".1" to {i64, i64, i64, i64, i64*, i64*, i64*}*
  %".4" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".3", i32 0, i32 0
  store i64 0, i64* %".4"
  %".6" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".3", i32 0, i32 1
  store i64 0, i64* %".6"
  %".8" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".3", i32 0, i32 3
  %".9" = load i64, i64* %".8"
  %".10" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".3", i32 0, i32 4
  %".11" = load i64*, i64** %".10"
  %".12" = bitcast i64* %".11" to i8*
  %".13" = add i64 %".9", 1
  %".14" = mul i64 %".13", 8
  call void @"llvm.memset.p0i8.i64"(i8* %".12", i8 0, i64 %".14", i1 0)
  ret void
}

define void @"rawlist_clear"(i8* %".1")
{
entry:
  %".3" = bitcast i8* %".1" to {i64, i64, i8*}*
  %".4" = getelementptr {i64, i64, i8*}, {i64, i64, i8*}* %".3", i32 0, i32 0
  store i64 0, i64* %".4"
  ret void
}

define i64 @"rawlist_str_push"(i8* %".1", i8* %".2")
{
entry:
  %".4" = bitcast i8* %".1" to {i64, i64, i8*}*
  %".5" = getelementptr {i64, i64, i8*}, {i64, i64, i8*}* %".4", i32 0, i32 0
  %".6" = load i64, i64* %".5"
  %".7" = getelementptr {i64, i64, i8*}, {i64, i64, i8*}* %".4", i32 0, i32 1
  %".8" = load i64, i64* %".7"
  %".9" = icmp eq i64 %".6", %".8"
  br i1 %".9", label %"grow", label %"do_push"
grow:
  %".11" = mul i64 %".8", 2
  %".12" = mul i64 %".11", 8
  %".13" = call i8* @"malloc"(i64 %".12")
  %".14" = icmp sgt i64 %".6", 0
  br i1 %".14", label %"grow_copy", label %"do_push"
grow_copy:
  %".16" = getelementptr {i64, i64, i8*}, {i64, i64, i8*}* %".4", i32 0, i32 2
  %".17" = load i8*, i8** %".16"
  %".18" = mul i64 %".6", 8
  call void @"llvm.memcpy.p0i8.p0i8.i64"(i8* %".13", i8* %".17", i64 %".18", i1 0)
  %".20" = getelementptr {i64, i64, i8*}, {i64, i64, i8*}* %".4", i32 0, i32 1
  store i64 %".11", i64* %".20"
  %".22" = getelementptr {i64, i64, i8*}, {i64, i64, i8*}* %".4", i32 0, i32 2
  store i8* %".13", i8** %".22"
  br label %"do_push"
do_push:
  %".25" = getelementptr {i64, i64, i8*}, {i64, i64, i8*}* %".4", i32 0, i32 2
  %".26" = load i8*, i8** %".25"
  %".27" = getelementptr {i64, i64, i8*}, {i64, i64, i8*}* %".4", i32 0, i32 0
  %".28" = load i64, i64* %".27"
  %".29" = bitcast i8* %".26" to i64*
  %".30" = call i8* @"rawstr_copy"(i8* %".2")
  %".31" = ptrtoint i8* %".30" to i64
  %".32" = getelementptr i64, i64* %".29", i64 %".28"
  store i64 %".31", i64* %".32"
  %".34" = add i64 %".28", 1
  %".35" = getelementptr {i64, i64, i8*}, {i64, i64, i8*}* %".4", i32 0, i32 0
  store i64 %".34", i64* %".35"
  ret i64 %".34"
}

define i8* @"rawlist_str_join"(i8* %".1", i8* %".2")
{
entry:
  %".4" = bitcast i8* %".1" to {i64, i64, i8*}*
  %".5" = getelementptr {i64, i64, i8*}, {i64, i64, i8*}* %".4", i32 0, i32 0
  %".6" = load i64, i64* %".5"
  %".7" = bitcast i8* %".2" to {i64, i64, i8*, i64}*
  %".8" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".7", i32 0, i32 0
  %".9" = load i64, i64* %".8"
  %".10" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".7", i32 0, i32 2
  %".11" = load i8*, i8** %".10"
  %"join_total" = alloca i64
  store i64 0, i64* %"join_total"
  %"join_si" = alloca i64
  store i64 0, i64* %"join_si"
  %"join_out" = alloca i8*
  br label %"join_size_cond"
join_size_cond:
  %".15" = load i64, i64* %"join_si"
  %".16" = icmp slt i64 %".15", %".6"
  br i1 %".16", label %"join_size", label %"join_alloc"
join_size:
  %".18" = getelementptr {i64, i64, i8*}, {i64, i64, i8*}* %".4", i32 0, i32 2
  %".19" = load i8*, i8** %".18"
  %".20" = bitcast i8* %".19" to i64*
  %".21" = getelementptr i64, i64* %".20", i64 %".15"
  %".22" = load i64, i64* %".21"
  %".23" = inttoptr i64 %".22" to i8*
  %".24" = bitcast i8* %".23" to {i64, i64, i8*, i64}*
  %".25" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".24", i32 0, i32 0
  %".26" = load i64, i64* %".25"
  %".27" = load i64, i64* %"join_total"
  %".28" = add i64 %".27", %".26"
  %".29" = add i64 %".15", 1
  %".30" = icmp slt i64 %".29", %".6"
  %".31" = add i64 %".28", %".9"
  %".32" = select  i1 %".30", i64 %".31", i64 %".28"
  store i64 %".32", i64* %"join_total"
  %".34" = add i64 %".15", 1
  store i64 %".34", i64* %"join_si"
  br label %"join_size_cond"
join_alloc:
  %".37" = load i64, i64* %"join_total"
  %".38" = call i8* @"malloc"(i64 %".37")
  store i8* %".38", i8** %"join_out"
  store i64 0, i64* %"join_si"
  br label %"join_copy_cond"
join_copy_cond:
  %".42" = load i64, i64* %"join_si"
  %".43" = icmp slt i64 %".42", %".6"
  br i1 %".43", label %"join_body", label %"join_done"
join_body:
  %".45" = icmp sgt i64 %".42", 0
  %".46" = load i8*, i8** %"join_out"
  %".47" = getelementptr i8, i8* %".46", i64 %".9"
  %".48" = select  i1 %".45", i8* %".47", i8* %".46"
  br i1 %".45", label %"join_sepblk", label %"join_itemblk"
join_done:
  %".70" = call i64 @"rawutf8_cp_count"(i8* %".38", i64 %".37")
  %".71" = call i8* @"malloc"(i64 32)
  %".72" = bitcast i8* %".71" to {i64, i64, i8*, i64}*
  %".73" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".72", i32 0, i32 0
  store i64 %".37", i64* %".73"
  %".75" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".72", i32 0, i32 1
  store i64 %".37", i64* %".75"
  %".77" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".72", i32 0, i32 2
  store i8* %".38", i8** %".77"
  %".79" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".72", i32 0, i32 3
  store i64 %".70", i64* %".79"
  %".81" = bitcast {i64, i64, i8*, i64}* %".72" to i8*
  ret i8* %".81"
join_sepblk:
  %".50" = load i8*, i8** %"join_out"
  call void @"llvm.memcpy.p0i8.p0i8.i64"(i8* %".50", i8* %".11", i64 %".9", i1 0)
  br label %"join_itemblk"
join_itemblk:
  %".53" = getelementptr {i64, i64, i8*}, {i64, i64, i8*}* %".4", i32 0, i32 2
  %".54" = load i8*, i8** %".53"
  %".55" = bitcast i8* %".54" to i64*
  %".56" = getelementptr i64, i64* %".55", i64 %".42"
  %".57" = load i64, i64* %".56"
  %".58" = inttoptr i64 %".57" to i8*
  %".59" = bitcast i8* %".58" to {i64, i64, i8*, i64}*
  %".60" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".59", i32 0, i32 2
  %".61" = load i8*, i8** %".60"
  %".62" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".59", i32 0, i32 0
  %".63" = load i64, i64* %".62"
  call void @"llvm.memcpy.p0i8.p0i8.i64"(i8* %".48", i8* %".61", i64 %".63", i1 0)
  %".65" = getelementptr i8, i8* %".48", i64 %".63"
  store i8* %".65", i8** %"join_out"
  %".67" = add i64 %".42", 1
  store i64 %".67", i64* %"join_si"
  br label %"join_copy_cond"
}

define i8* @"rawlist_str_pop"(i8* %".1")
{
entry:
  %".3" = bitcast i8* %".1" to {i64, i64, i8*}*
  %".4" = getelementptr {i64, i64, i8*}, {i64, i64, i8*}* %".3", i32 0, i32 0
  %".5" = load i64, i64* %".4"
  %".6" = icmp eq i64 %".5", 0
  br i1 %".6", label %"pop_empty", label %"pop_ok"
pop_empty:
  %".8" = getelementptr [32 x i8], [32 x i8]* @"str.IndexError_3a_20pop_20from_20empty_20list", i32 0, i32 0
  call void @"silu_panic"(i8* %".8")
  unreachable
pop_ok:
  %".11" = getelementptr {i64, i64, i8*}, {i64, i64, i8*}* %".3", i32 0, i32 2
  %".12" = load i8*, i8** %".11"
  %".13" = sub i64 %".5", 1
  %".14" = bitcast i8* %".12" to i64*
  %".15" = getelementptr i64, i64* %".14", i64 %".13"
  %".16" = load i64, i64* %".15"
  %".17" = inttoptr i64 %".16" to i8*
  %".18" = call i8* @"rawstr_copy"(i8* %".17")
  %".19" = inttoptr i64 %".16" to i8*
  call void @"rawstr_free"(i8* %".19")
  store i64 0, i64* %".15"
  %".22" = getelementptr {i64, i64, i8*}, {i64, i64, i8*}* %".3", i32 0, i32 0
  store i64 %".13", i64* %".22"
  ret i8* %".18"
}

define i64 @"rawstr_ord"(i8* %".1")
{
entry:
  %".3" = bitcast i8* %".1" to {i64, i64, i8*, i64}*
  %".4" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".3", i32 0, i32 3
  %".5" = load i64, i64* %".4"
  %".6" = icmp eq i64 %".5", 1
  br i1 %".6", label %"ord_ok", label %"ord_panic"
ord_panic:
  %".8" = call i8* @"malloc"(i64 160)
  %".9" = getelementptr [71 x i8], [71 x i8]* @"str.TypeError_3a_20ord_28_29_20expected_20a_20character_2c_20but_20string_20of_20length_20_25lld_20found", i32 0, i32 0
  %".10" = call i32 (i8*, i64, i8*, ...) @"snprintf"(i8* %".8", i64 160, i8* %".9", i64 %".5")
  call void @"silu_panic"(i8* %".8")
  unreachable
ord_ok:
  %".13" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".3", i32 0, i32 2
  %".14" = load i8*, i8** %".13"
  %".15" = getelementptr i8, i8* %".14", i64 0
  %".16" = load i8, i8* %".15"
  %".17" = zext i8 %".16" to i64
  %".18" = icmp slt i64 %".17", 128
  br i1 %".18", label %"ord_ascii", label %"ord_multi"
ord_ascii:
  ret i64 %".17"
ord_multi:
  %".21" = and i8 %".16", 224
  %".22" = icmp eq i8 %".21", 192
  %".23" = and i8 %".16", 240
  %".24" = icmp eq i8 %".23", 224
  %".25" = and i8 %".16", 248
  %".26" = icmp eq i8 %".25", 240
  %".27" = select  i1 %".26", i64 4, i64 1
  %".28" = select  i1 %".24", i64 3, i64 %".27"
  %".29" = select  i1 %".22", i64 2, i64 %".28"
  %".30" = icmp eq i64 %".29", 2
  br i1 %".30", label %"ord_two", label %"ord_more"
ord_two:
  %".32" = and i64 %".17", 31
  %".33" = shl i64 %".32", 6
  %".34" = getelementptr i8, i8* %".14", i64 1
  %".35" = load i8, i8* %".34"
  %".36" = zext i8 %".35" to i64
  %".37" = and i64 %".36", 63
  %".38" = or i64 %".33", %".37"
  br label %"ord_join"
ord_more:
  %".40" = icmp eq i64 %".29", 3
  br i1 %".40", label %"ord_three", label %"ord_four"
ord_three:
  %".42" = and i64 %".17", 15
  %".43" = shl i64 %".42", 12
  %".44" = getelementptr i8, i8* %".14", i64 1
  %".45" = load i8, i8* %".44"
  %".46" = zext i8 %".45" to i64
  %".47" = and i64 %".46", 63
  %".48" = shl i64 %".47", 6
  %".49" = or i64 %".43", %".48"
  %".50" = getelementptr i8, i8* %".14", i64 2
  %".51" = load i8, i8* %".50"
  %".52" = zext i8 %".51" to i64
  %".53" = and i64 %".52", 63
  %".54" = or i64 %".49", %".53"
  br label %"ord_join"
ord_four:
  %".56" = and i64 %".17", 7
  %".57" = shl i64 %".56", 18
  %".58" = getelementptr i8, i8* %".14", i64 1
  %".59" = load i8, i8* %".58"
  %".60" = zext i8 %".59" to i64
  %".61" = and i64 %".60", 63
  %".62" = shl i64 %".61", 12
  %".63" = or i64 %".57", %".62"
  %".64" = getelementptr i8, i8* %".14", i64 2
  %".65" = load i8, i8* %".64"
  %".66" = zext i8 %".65" to i64
  %".67" = and i64 %".66", 63
  %".68" = shl i64 %".67", 6
  %".69" = getelementptr i8, i8* %".14", i64 3
  %".70" = load i8, i8* %".69"
  %".71" = zext i8 %".70" to i64
  %".72" = and i64 %".71", 63
  %".73" = or i64 %".68", %".72"
  %".74" = or i64 %".63", %".73"
  br label %"ord_join"
ord_join:
  %".76" = phi  i64 [%".38", %"ord_two"], [%".54", %"ord_three"], [%".74", %"ord_four"]
  ret i64 %".76"
}

@"str.TypeError_3a_20ord_28_29_20expected_20a_20character_2c_20but_20string_20of_20length_20_25lld_20found" = constant [71 x i8] c"TypeError: ord() expected a character, but string of length %lld found\00"
define i64 @"view_ord"(i8* %".1", i64 %".2")
{
entry:
  %".4" = icmp eq i64 %".2", 1
  br i1 %".4", label %"v_one", label %"v_two"
v_one:
  %".6" = getelementptr i8, i8* %".1", i64 0
  %".7" = load i8, i8* %".6"
  %".8" = zext i8 %".7" to i64
  ret i64 %".8"
v_two:
  %".10" = getelementptr i8, i8* %".1", i64 0
  %".11" = load i8, i8* %".10"
  %".12" = zext i8 %".11" to i64
  %".13" = getelementptr i8, i8* %".1", i64 1
  %".14" = load i8, i8* %".13"
  %".15" = zext i8 %".14" to i64
  %".16" = and i64 %".15", 63
  %".17" = and i64 %".12", 31
  %".18" = shl i64 %".17", 6
  %".19" = or i64 %".18", %".16"
  %".20" = icmp eq i64 %".2", 2
  br i1 %".20", label %"v_join", label %"v_more"
v_more:
  %".22" = getelementptr i8, i8* %".1", i64 2
  %".23" = load i8, i8* %".22"
  %".24" = zext i8 %".23" to i64
  %".25" = and i64 %".24", 63
  %".26" = and i64 %".12", 15
  %".27" = shl i64 %".26", 12
  %".28" = shl i64 %".16", 6
  %".29" = or i64 %".27", %".28"
  %".30" = or i64 %".29", %".25"
  %".31" = icmp eq i64 %".2", 3
  br i1 %".31", label %"v_three", label %"v_four"
v_three:
  br label %"v_join"
v_four:
  %".34" = and i64 %".12", 7
  %".35" = shl i64 %".34", 18
  %".36" = shl i64 %".16", 12
  %".37" = or i64 %".35", %".36"
  %".38" = shl i64 %".25", 6
  %".39" = getelementptr i8, i8* %".1", i64 3
  %".40" = load i8, i8* %".39"
  %".41" = zext i8 %".40" to i64
  %".42" = and i64 %".41", 63
  %".43" = or i64 %".38", %".42"
  %".44" = or i64 %".37", %".43"
  br label %"v_join"
v_join:
  %".46" = phi  i64 [%".19", %"v_two"], [%".30", %"v_three"], [%".44", %"v_four"]
  ret i64 %".46"
}

define i8* @"rawstr_chr"(i64 %".1")
{
entry:
  %".3" = icmp sge i64 %".1", 0
  %".4" = icmp sle i64 %".1", 1114111
  %".5" = and i1 %".3", %".4"
  br i1 %".5", label %"chr_ok", label %"chr_panic"
chr_panic:
  %".7" = getelementptr [35 x i8], [35 x i8]* @"str.ValueError_3a_20chr_28_29_20arg_20out_20of_20range", i32 0, i32 0
  call void @"silu_panic"(i8* %".7")
  unreachable
chr_ok:
  %"chr_buf" = alloca i8, i32 4
  %".10" = icmp slt i64 %".1", 128
  br i1 %".10", label %"chr_one", label %"chr_more1"
chr_one:
  %".12" = trunc i64 %".1" to i8
  %".13" = getelementptr i8, i8* %"chr_buf", i32 0
  store i8 %".12", i8* %".13"
  br label %"chr_make"
chr_more1:
  %".16" = icmp slt i64 %".1", 2048
  br i1 %".16", label %"chr_two", label %"chr_more2"
chr_two:
  %".18" = lshr i64 %".1", 6
  %".19" = or i64 192, %".18"
  %".20" = trunc i64 %".19" to i8
  %".21" = getelementptr i8, i8* %"chr_buf", i32 0
  store i8 %".20", i8* %".21"
  %".23" = and i64 %".1", 63
  %".24" = or i64 128, %".23"
  %".25" = trunc i64 %".24" to i8
  %".26" = getelementptr i8, i8* %"chr_buf", i32 1
  store i8 %".25", i8* %".26"
  br label %"chr_make"
chr_more2:
  %".29" = icmp slt i64 %".1", 65536
  br i1 %".29", label %"chr_three", label %"chr_four"
chr_three:
  %".31" = lshr i64 %".1", 12
  %".32" = or i64 224, %".31"
  %".33" = trunc i64 %".32" to i8
  %".34" = getelementptr i8, i8* %"chr_buf", i32 0
  store i8 %".33", i8* %".34"
  %".36" = lshr i64 %".1", 6
  %".37" = and i64 %".36", 63
  %".38" = or i64 128, %".37"
  %".39" = trunc i64 %".38" to i8
  %".40" = getelementptr i8, i8* %"chr_buf", i32 1
  store i8 %".39", i8* %".40"
  %".42" = and i64 %".1", 63
  %".43" = or i64 128, %".42"
  %".44" = trunc i64 %".43" to i8
  %".45" = getelementptr i8, i8* %"chr_buf", i32 2
  store i8 %".44", i8* %".45"
  br label %"chr_make"
chr_four:
  %".48" = lshr i64 %".1", 18
  %".49" = or i64 240, %".48"
  %".50" = trunc i64 %".49" to i8
  %".51" = getelementptr i8, i8* %"chr_buf", i32 0
  store i8 %".50", i8* %".51"
  %".53" = lshr i64 %".1", 12
  %".54" = and i64 %".53", 63
  %".55" = or i64 128, %".54"
  %".56" = trunc i64 %".55" to i8
  %".57" = getelementptr i8, i8* %"chr_buf", i32 1
  store i8 %".56", i8* %".57"
  %".59" = lshr i64 %".1", 6
  %".60" = and i64 %".59", 63
  %".61" = or i64 128, %".60"
  %".62" = trunc i64 %".61" to i8
  %".63" = getelementptr i8, i8* %"chr_buf", i32 2
  store i8 %".62", i8* %".63"
  %".65" = and i64 %".1", 63
  %".66" = or i64 128, %".65"
  %".67" = trunc i64 %".66" to i8
  %".68" = getelementptr i8, i8* %"chr_buf", i32 3
  store i8 %".67", i8* %".68"
  br label %"chr_make"
chr_make:
  %".71" = phi  i64 [1, %"chr_one"], [2, %"chr_two"], [3, %"chr_three"], [4, %"chr_four"]
  %".72" = call i8* @"rawstr_new_copy"(i8* %"chr_buf", i64 %".71")
  ret i8* %".72"
}

@"str.ValueError_3a_20chr_28_29_20arg_20out_20of_20range" = constant [35 x i8] c"ValueError: chr() arg out of range\00"
define i8* @"rawstr_strip"(i8* %".1")
{
entry:
  %".3" = bitcast i8* %".1" to {i64, i64, i8*, i64}*
  %".4" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".3", i32 0, i32 2
  %".5" = load i8*, i8** %".4"
  %".6" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".3", i32 0, i32 0
  %".7" = load i64, i64* %".6"
  %"strip_lo" = alloca i64
  %"strip_hi" = alloca i64
  store i64 0, i64* %"strip_lo"
  store i64 %".7", i64* %"strip_hi"
  br label %"strip_lo_cond"
strip_lo_cond:
  %".11" = load i64, i64* %"strip_lo"
  %".12" = load i64, i64* %"strip_hi"
  %".13" = icmp slt i64 %".11", %".12"
  %".14" = getelementptr i8, i8* %".5", i64 %".11"
  %".15" = load i8, i8* %".14"
  %".16" = icmp eq i8 %".15", 32
  %".17" = icmp sge i8 %".15", 9
  %".18" = icmp sle i8 %".15", 13
  %".19" = and i1 %".17", %".18"
  %".20" = or i1 %".16", %".19"
  %".21" = and i1 %".13", %".20"
  br i1 %".21", label %"strip_lo_body", label %"strip_hi_cond"
strip_lo_body:
  %".23" = add i64 %".11", 1
  store i64 %".23", i64* %"strip_lo"
  br label %"strip_lo_cond"
strip_hi_cond:
  %".26" = load i64, i64* %"strip_hi"
  %".27" = load i64, i64* %"strip_lo"
  %".28" = icmp sgt i64 %".26", %".27"
  %".29" = sub i64 %".26", 1
  %".30" = getelementptr i8, i8* %".5", i64 %".29"
  %".31" = load i8, i8* %".30"
  %".32" = icmp eq i8 %".31", 32
  %".33" = icmp sge i8 %".31", 9
  %".34" = icmp sle i8 %".31", 13
  %".35" = and i1 %".33", %".34"
  %".36" = or i1 %".32", %".35"
  %".37" = and i1 %".28", %".36"
  br i1 %".37", label %"strip_hi_body", label %"strip_done"
strip_hi_body:
  %".39" = sub i64 %".26", 1
  store i64 %".39", i64* %"strip_hi"
  br label %"strip_hi_cond"
strip_done:
  %".42" = load i64, i64* %"strip_lo"
  %".43" = load i64, i64* %"strip_hi"
  %".44" = getelementptr i8, i8* %".5", i64 %".42"
  %".45" = sub i64 %".43", %".42"
  %".46" = call i8* @"rawstr_new_copy"(i8* %".44", i64 %".45")
  ret i8* %".46"
}

define i1 @"rawstr_starts_with"(i8* %".1", i8* %".2", i64 %".3")
{
entry:
  %".5" = bitcast i8* %".1" to {i64, i64, i8*, i64}*
  %".6" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".5", i32 0, i32 0
  %".7" = load i64, i64* %".6"
  %".8" = icmp sle i64 %".3", %".7"
  br i1 %".8", label %"affix_cmp", label %"affix_false"
affix_cmp:
  %".10" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".5", i32 0, i32 2
  %".11" = load i8*, i8** %".10"
  %".12" = call i32 @"memcmp"(i8* %".11", i8* %".2", i64 %".3")
  %".13" = icmp eq i32 %".12", 0
  br label %"affix_join"
affix_false:
  br label %"affix_join"
affix_join:
  %".16" = phi  i1 [%".13", %"affix_cmp"], [0, %"affix_false"]
  ret i1 %".16"
}

define i1 @"rawstr_ends_with"(i8* %".1", i8* %".2", i64 %".3")
{
entry:
  %".5" = bitcast i8* %".1" to {i64, i64, i8*, i64}*
  %".6" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".5", i32 0, i32 0
  %".7" = load i64, i64* %".6"
  %".8" = icmp sle i64 %".3", %".7"
  br i1 %".8", label %"affix_cmp", label %"affix_false"
affix_cmp:
  %".10" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".5", i32 0, i32 2
  %".11" = load i8*, i8** %".10"
  %".12" = sub i64 %".7", %".3"
  %".13" = getelementptr i8, i8* %".11", i64 %".12"
  %".14" = call i32 @"memcmp"(i8* %".13", i8* %".2", i64 %".3")
  %".15" = icmp eq i32 %".14", 0
  br label %"affix_join"
affix_false:
  br label %"affix_join"
affix_join:
  %".18" = phi  i1 [%".15", %"affix_cmp"], [0, %"affix_false"]
  ret i1 %".18"
}

define {i64, i64} @"rawstr_adjust_range"(i8* %".1", i64 %".2", i64 %".3")
{
entry:
  %".5" = bitcast i8* %".1" to {i64, i64, i8*, i64}*
  %".6" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".5", i32 0, i32 3
  %".7" = load i64, i64* %".6"
  %".8" = icmp slt i64 %".3", 0
  %".9" = add i64 %".3", %".7"
  %".10" = select  i1 %".8", i64 %".9", i64 %".3"
  %".11" = icmp slt i64 %".10", 0
  %".12" = select  i1 %".11", i64 0, i64 %".10"
  %".13" = icmp sgt i64 %".12", %".7"
  %".14" = select  i1 %".13", i64 %".7", i64 %".12"
  %".15" = icmp slt i64 %".2", 0
  %".16" = add i64 %".2", %".7"
  %".17" = select  i1 %".15", i64 %".16", i64 %".2"
  %".18" = icmp slt i64 %".17", 0
  %".19" = select  i1 %".18", i64 0, i64 %".17"
  %".20" = insertvalue {i64, i64} undef, i64 %".19", 0
  %".21" = insertvalue {i64, i64} %".20", i64 %".14", 1
  ret {i64, i64} %".21"
}

define {i64, i64} @"rawstr_cp_bounds"(i8* %".1", i64 %".2", i64 %".3")
{
entry:
  %".5" = bitcast i8* %".1" to {i64, i64, i8*, i64}*
  %".6" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".5", i32 0, i32 0
  %".7" = load i64, i64* %".6"
  %".8" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".5", i32 0, i32 3
  %".9" = load i64, i64* %".8"
  %".10" = icmp eq i64 %".7", %".9"
  %".11" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".5", i32 0, i32 2
  %".12" = load i8*, i8** %".11"
  %"cb_byte" = alloca i64
  %"cb_seen" = alloca i64
  %"cb_lo" = alloca i64
  store i64 0, i64* %"cb_byte"
  store i64 0, i64* %"cb_seen"
  store i64 0, i64* %"cb_lo"
  br i1 %".10", label %"cb_ascii", label %"cb_cond"
cb_ascii:
  %".17" = insertvalue {i64, i64} undef, i64 %".2", 0
  %".18" = insertvalue {i64, i64} %".17", i64 %".3", 1
  ret {i64, i64} %".18"
cb_cond:
  %".20" = load i64, i64* %"cb_byte"
  %".21" = icmp slt i64 %".20", %".7"
  br i1 %".21", label %"cb_guard", label %"cb_done"
cb_guard:
  %".23" = getelementptr i8, i8* %".12", i64 %".20"
  %".24" = load i8, i8* %".23"
  %".25" = and i8 %".24", 192
  %".26" = icmp ne i8 %".25", 128
  %".27" = load i64, i64* %"cb_seen"
  %".28" = icmp slt i64 %".27", %".3"
  %".29" = xor i1 %".26", -1
  %".30" = or i1 %".28", %".29"
  br i1 %".30", label %"cb_body", label %"cb_done"
cb_body:
  %".32" = icmp eq i64 %".27", %".2"
  %".33" = load i64, i64* %"cb_lo"
  %".34" = select  i1 %".32", i64 %".20", i64 %".33"
  store i64 %".34", i64* %"cb_lo"
  %".36" = add i64 %".27", 1
  %".37" = select  i1 %".26", i64 %".36", i64 %".27"
  store i64 %".37", i64* %"cb_seen"
  %".39" = add i64 %".20", 1
  store i64 %".39", i64* %"cb_byte"
  br label %"cb_cond"
cb_done:
  %".42" = load i64, i64* %"cb_byte"
  %".43" = icmp eq i64 %".2", %".3"
  %".44" = load i64, i64* %"cb_lo"
  %".45" = select  i1 %".43", i64 %".42", i64 %".44"
  %".46" = insertvalue {i64, i64} undef, i64 %".45", 0
  %".47" = insertvalue {i64, i64} %".46", i64 %".42", 1
  ret {i64, i64} %".47"
}

define i64 @"rawstr_find_range"(i8* %".1", i8* %".2", i64 %".3", i64 %".4", i64 %".5")
{
entry:
  %".7" = call {i64, i64} @"rawstr_adjust_range"(i8* %".1", i64 %".4", i64 %".5")
  %".8" = extractvalue {i64, i64} %".7", 0
  %".9" = extractvalue {i64, i64} %".7", 1
  %"fr_b" = alloca i64
  %".10" = icmp sgt i64 %".8", %".9"
  br i1 %".10", label %"fr_not_found", label %"fr_window"
fr_window:
  %".12" = icmp eq i64 %".3", 0
  br i1 %".12", label %"fr_empty", label %"fr_init"
fr_empty:
  ret i64 %".8"
fr_init:
  %".15" = call {i64, i64} @"rawstr_cp_bounds"(i8* %".1", i64 %".8", i64 %".9")
  %".16" = extractvalue {i64, i64} %".15", 0
  %".17" = extractvalue {i64, i64} %".15", 1
  store i64 %".16", i64* %"fr_b"
  br label %"fr_cond"
fr_cond:
  %".20" = sub i64 %".17", %".3"
  %".21" = load i64, i64* %"fr_b"
  %".22" = icmp sle i64 %".21", %".20"
  br i1 %".22", label %"fr_body", label %"fr_not_found"
fr_body:
  %".24" = bitcast i8* %".1" to {i64, i64, i8*, i64}*
  %".25" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".24", i32 0, i32 2
  %".26" = load i8*, i8** %".25"
  %".27" = load i64, i64* %"fr_b"
  %".28" = getelementptr i8, i8* %".26", i64 %".27"
  %".29" = load i8, i8* %".28"
  %".30" = and i8 %".29", 192
  %".31" = icmp ne i8 %".30", 128
  br i1 %".31", label %"fr_boundary", label %"fr_advance"
fr_boundary:
  %".33" = getelementptr i8, i8* %".26", i64 %".27"
  %".34" = call i32 @"memcmp"(i8* %".33", i8* %".2", i64 %".3")
  %".35" = icmp eq i32 %".34", 0
  br i1 %".35", label %"fr_hit", label %"fr_advance"
fr_hit:
  %".37" = call i64 @"rawutf8_cp_count"(i8* %".26", i64 %".27")
  ret i64 %".37"
fr_advance:
  %".39" = add i64 %".27", 1
  store i64 %".39", i64* %"fr_b"
  br label %"fr_cond"
fr_not_found:
  ret i64 -1
}

define i64 @"rawstr_rfind_range"(i8* %".1", i8* %".2", i64 %".3", i64 %".4", i64 %".5")
{
entry:
  %".7" = call {i64, i64} @"rawstr_adjust_range"(i8* %".1", i64 %".4", i64 %".5")
  %".8" = extractvalue {i64, i64} %".7", 0
  %".9" = extractvalue {i64, i64} %".7", 1
  %"fr_b" = alloca i64
  %".10" = icmp sgt i64 %".8", %".9"
  br i1 %".10", label %"fr_not_found", label %"fr_window"
fr_window:
  %".12" = icmp eq i64 %".3", 0
  br i1 %".12", label %"fr_empty", label %"fr_init"
fr_empty:
  ret i64 %".9"
fr_init:
  %".15" = call {i64, i64} @"rawstr_cp_bounds"(i8* %".1", i64 %".8", i64 %".9")
  %".16" = extractvalue {i64, i64} %".15", 0
  %".17" = extractvalue {i64, i64} %".15", 1
  %".18" = sub i64 %".17", %".3"
  store i64 %".18", i64* %"fr_b"
  br label %"fr_cond"
fr_cond:
  %".21" = load i64, i64* %"fr_b"
  %".22" = icmp sge i64 %".21", %".16"
  br i1 %".22", label %"fr_body", label %"fr_not_found"
fr_body:
  %".24" = bitcast i8* %".1" to {i64, i64, i8*, i64}*
  %".25" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".24", i32 0, i32 2
  %".26" = load i8*, i8** %".25"
  %".27" = load i64, i64* %"fr_b"
  %".28" = getelementptr i8, i8* %".26", i64 %".27"
  %".29" = load i8, i8* %".28"
  %".30" = and i8 %".29", 192
  %".31" = icmp ne i8 %".30", 128
  br i1 %".31", label %"fr_boundary", label %"fr_advance"
fr_boundary:
  %".33" = getelementptr i8, i8* %".26", i64 %".27"
  %".34" = call i32 @"memcmp"(i8* %".33", i8* %".2", i64 %".3")
  %".35" = icmp eq i32 %".34", 0
  br i1 %".35", label %"fr_hit", label %"fr_advance"
fr_hit:
  %".37" = call i64 @"rawutf8_cp_count"(i8* %".26", i64 %".27")
  ret i64 %".37"
fr_advance:
  %".39" = sub i64 %".27", 1
  store i64 %".39", i64* %"fr_b"
  br label %"fr_cond"
fr_not_found:
  ret i64 -1
}

define i1 @"rawstr_starts_range"(i8* %".1", i8* %".2", i64 %".3", i64 %".4", i64 %".5")
{
entry:
  %".7" = call {i64, i64} @"rawstr_adjust_range"(i8* %".1", i64 %".4", i64 %".5")
  %".8" = extractvalue {i64, i64} %".7", 0
  %".9" = extractvalue {i64, i64} %".7", 1
  %".10" = icmp sgt i64 %".8", %".9"
  br i1 %".10", label %"sr_no", label %"sr_window"
sr_window:
  %".12" = call {i64, i64} @"rawstr_cp_bounds"(i8* %".1", i64 %".8", i64 %".9")
  %".13" = extractvalue {i64, i64} %".12", 0
  %".14" = extractvalue {i64, i64} %".12", 1
  %".15" = sub i64 %".14", %".13"
  %".16" = icmp sle i64 %".3", %".15"
  br i1 %".16", label %"sr_fits", label %"sr_no"
sr_fits:
  %".18" = bitcast i8* %".1" to {i64, i64, i8*, i64}*
  %".19" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".18", i32 0, i32 2
  %".20" = load i8*, i8** %".19"
  %".21" = getelementptr i8, i8* %".20", i64 %".13"
  %".22" = call i32 @"memcmp"(i8* %".21", i8* %".2", i64 %".3")
  %".23" = icmp eq i32 %".22", 0
  ret i1 %".23"
sr_no:
  ret i1 0
}

define i1 @"rawstr_ends_range"(i8* %".1", i8* %".2", i64 %".3", i64 %".4", i64 %".5")
{
entry:
  %".7" = call {i64, i64} @"rawstr_adjust_range"(i8* %".1", i64 %".4", i64 %".5")
  %".8" = extractvalue {i64, i64} %".7", 0
  %".9" = extractvalue {i64, i64} %".7", 1
  %".10" = icmp sgt i64 %".8", %".9"
  br i1 %".10", label %"sr_no", label %"sr_window"
sr_window:
  %".12" = call {i64, i64} @"rawstr_cp_bounds"(i8* %".1", i64 %".8", i64 %".9")
  %".13" = extractvalue {i64, i64} %".12", 0
  %".14" = extractvalue {i64, i64} %".12", 1
  %".15" = sub i64 %".14", %".13"
  %".16" = icmp sle i64 %".3", %".15"
  br i1 %".16", label %"sr_fits", label %"sr_no"
sr_fits:
  %".18" = bitcast i8* %".1" to {i64, i64, i8*, i64}*
  %".19" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".18", i32 0, i32 2
  %".20" = load i8*, i8** %".19"
  %".21" = sub i64 %".14", %".3"
  %".22" = getelementptr i8, i8* %".20", i64 %".21"
  %".23" = call i32 @"memcmp"(i8* %".22", i8* %".2", i64 %".3")
  %".24" = icmp eq i32 %".23", 0
  ret i1 %".24"
sr_no:
  ret i1 0
}

define i64 @"rawstr_digit_val"(i8 %".1")
{
entry:
  %".3" = zext i8 %".1" to i64
  %".4" = icmp sle i64 %".3", 57
  br i1 %".4", label %"dv_dec", label %"dv_low"
dv_dec:
  %".6" = icmp sge i64 %".3", 48
  %".7" = sub i64 %".3", 48
  %".8" = select  i1 %".6", i64 %".7", i64 -1
  ret i64 %".8"
dv_low:
  %".10" = icmp sge i64 %".3", 97
  br i1 %".10", label %"dv_az", label %"dv_up"
dv_az:
  %".12" = icmp sle i64 %".3", 122
  %".13" = sub i64 %".3", 87
  %".14" = select  i1 %".12", i64 %".13", i64 -1
  ret i64 %".14"
dv_up:
  %".16" = icmp sge i64 %".3", 65
  %".17" = sub i64 %".3", 55
  %".18" = select  i1 %".16", i64 %".17", i64 -1
  ret i64 %".18"
}

define i1 @"rawstr_byte_is_space"(i8 %".1")
{
entry:
  %".3" = icmp sle i8 9, %".1"
  %".4" = icmp sle i8 %".1", 13
  %".5" = and i1 %".3", %".4"
  %".6" = icmp eq i8 %".1", 32
  %".7" = or i1 %".6", %".5"
  ret i1 %".7"
}

define i32 @"rawstr_parse_int"(i8* %".1", i64 %".2", i64* %".3")
{
entry:
  %".5" = bitcast i8* %".1" to {i64, i64, i8*, i64}*
  %".6" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".5", i32 0, i32 0
  %".7" = load i64, i64* %".6"
  %".8" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".5", i32 0, i32 2
  %".9" = load i8*, i8** %".8"
  %"pi_i" = alloca i64
  %"pi_v" = alloca i64
  %"pi_d" = alloca i64
  %"pi_b" = alloca i64
  %"pi_ob" = alloca i64
  %"pi_pv" = alloca i1
  %"pi_ov" = alloca i1
  %"pi_ng" = alloca i1
  %"pi_z0" = alloca i1
  %"pi_px" = alloca i1
  store i64 0, i64* %"pi_i"
  store i64 0, i64* %"pi_v"
  store i64 0, i64* %"pi_d"
  store i64 %".2", i64* %"pi_b"
  store i64 %".2", i64* %"pi_ob"
  store i1 0, i1* %"pi_pv"
  store i1 0, i1* %"pi_ov"
  store i1 0, i1* %"pi_ng"
  store i1 0, i1* %"pi_z0"
  store i1 0, i1* %"pi_px"
  br label %"pi_ws1"
pi_bad:
  ret i32 1
pi_bad_base:
  ret i32 2
pi_too_big:
  ret i32 3
pi_ws1:
  %".21" = load i64, i64* %"pi_i"
  %".22" = icmp slt i64 %".21", %".7"
  br i1 %".22", label %"pi_ws1_chk", label %"pi_sign_chk"
pi_ws1_chk:
  %".24" = load i64, i64* %"pi_i"
  %".25" = getelementptr i8, i8* %".9", i64 %".24"
  %".26" = load i8, i8* %".25"
  %".27" = call i1 @"rawstr_byte_is_space"(i8 %".26")
  br i1 %".27", label %"pi_ws1_body", label %"pi_sign_chk"
pi_ws1_body:
  %".29" = load i64, i64* %"pi_i"
  %".30" = add i64 %".29", 1
  store i64 %".30", i64* %"pi_i"
  br label %"pi_ws1"
pi_sign_chk:
  %".33" = load i64, i64* %"pi_i"
  %".34" = icmp slt i64 %".33", %".7"
  br i1 %".34", label %"pi_sign_l", label %"pi_pre_chk"
pi_sign_l:
  %".36" = load i64, i64* %"pi_i"
  %".37" = getelementptr i8, i8* %".9", i64 %".36"
  %".38" = load i8, i8* %".37"
  %".39" = icmp eq i8 %".38", 45
  %".40" = icmp eq i8 %".38", 43
  %".41" = or i1 %".39", %".40"
  br i1 %".41", label %"pi_sign_l2", label %"pi_pre_chk"
pi_sign_l2:
  br i1 %".39", label %"pi_sign_neg", label %"pi_sign_pos"
pi_sign_neg:
  store i1 1, i1* %"pi_ng"
  br label %"pi_sign_pos"
pi_sign_pos:
  %".46" = load i64, i64* %"pi_i"
  %".47" = add i64 %".46", 1
  store i64 %".47", i64* %"pi_i"
  br label %"pi_pre_chk"
pi_pre_chk:
  %".50" = load i64, i64* %"pi_i"
  %".51" = icmp slt i64 %".50", %".7"
  br i1 %".51", label %"pi_pre_l1", label %"pi_pre_none"
pi_pre_l1:
  %".53" = load i64, i64* %"pi_i"
  %".54" = getelementptr i8, i8* %".9", i64 %".53"
  %".55" = load i8, i8* %".54"
  %".56" = icmp eq i8 %".55", 48
  br i1 %".56", label %"pi_pre_l2", label %"pi_pre_none"
pi_pre_l2:
  %".58" = load i64, i64* %"pi_i"
  %".59" = add i64 %".58", 1
  %".60" = icmp slt i64 %".59", %".7"
  br i1 %".60", label %"pi_pre_l3", label %"pi_pre_none"
pi_pre_l3:
  %".62" = getelementptr i8, i8* %".9", i64 %".59"
  %".63" = load i8, i8* %".62"
  %".64" = or i8 %".63", 32
  %".65" = icmp eq i8 %".64", 120
  %".66" = icmp eq i8 %".64", 111
  %".67" = icmp eq i8 %".64", 98
  %".68" = select  i1 %".67", i64 2, i64 0
  %".69" = select  i1 %".66", i64 8, i64 %".68"
  %".70" = select  i1 %".65", i64 16, i64 %".69"
  %".71" = icmp ne i64 %".70", 0
  store i1 %".71", i1* %"pi_px"
  %".73" = load i1, i1* %"pi_px"
  br i1 %".73", label %"pi_pre_has", label %"pi_pre_none"
pi_pre_has:
  %".75" = load i64, i64* %"pi_b"
  %".76" = icmp eq i64 %".75", 0
  br i1 %".76", label %"pi_pre_set", label %"pi_pre_cmp"
pi_pre_set:
  store i64 %".70", i64* %"pi_b"
  br label %"pi_pre_skip"
pi_pre_cmp:
  %".80" = icmp eq i64 %".75", %".70"
  br i1 %".80", label %"pi_pre_skip", label %"pi_bad"
pi_pre_skip:
  %".82" = load i64, i64* %"pi_i"
  %".83" = add i64 %".82", 2
  store i64 %".83", i64* %"pi_i"
  store i1 1, i1* %"pi_pv"
  br label %"pi_base_chk"
pi_pre_none:
  br label %"pi_base_chk"
pi_base_chk:
  %".88" = load i64, i64* %"pi_b"
  %".89" = icmp eq i64 %".88", 0
  %".90" = load i64, i64* %"pi_b"
  %".91" = select  i1 %".89", i64 10, i64 %".90"
  store i64 %".91", i64* %"pi_b"
  %".93" = icmp slt i64 %".91", 2
  %".94" = icmp sgt i64 %".91", 36
  %".95" = or i1 %".93", %".94"
  br i1 %".95", label %"pi_bad_base", label %"pi_zero_chk"
pi_zero_chk:
  %".97" = load i64, i64* %"pi_ob"
  %".98" = icmp eq i64 %".97", 0
  %".99" = load i1, i1* %"pi_px"
  %".100" = xor i1 %".99", -1
  %".101" = and i1 %".98", %".100"
  br i1 %".101", label %"pi_zero_l1", label %"pi_dig_head"
pi_zero_l1:
  %".103" = load i64, i64* %"pi_i"
  %".104" = icmp slt i64 %".103", %".7"
  br i1 %".104", label %"pi_zero_l2", label %"pi_dig_head"
pi_zero_l2:
  %".106" = load i64, i64* %"pi_i"
  %".107" = getelementptr i8, i8* %".9", i64 %".106"
  %".108" = load i8, i8* %".107"
  %".109" = icmp eq i8 %".108", 48
  store i1 %".109", i1* %"pi_z0"
  br label %"pi_dig_head"
pi_dig_head:
  %".112" = load i64, i64* %"pi_i"
  %".113" = icmp slt i64 %".112", %".7"
  br i1 %".113", label %"pi_dig_body", label %"pi_end_chk"
pi_dig_body:
  %".115" = load i64, i64* %"pi_i"
  %".116" = getelementptr i8, i8* %".9", i64 %".115"
  %".117" = load i8, i8* %".116"
  %".118" = icmp eq i8 %".117", 95
  br i1 %".118", label %"pi_dig_und", label %"pi_dig_val"
pi_dig_und:
  %".120" = load i1, i1* %"pi_pv"
  br i1 %".120", label %"pi_dig_und_ok", label %"pi_bad"
pi_dig_und_ok:
  store i1 0, i1* %"pi_pv"
  %".123" = load i64, i64* %"pi_i"
  %".124" = add i64 %".123", 1
  store i64 %".124", i64* %"pi_i"
  br label %"pi_dig_head"
pi_dig_val:
  %".127" = call i64 @"rawstr_digit_val"(i8 %".117")
  %".128" = icmp sge i64 %".127", 0
  %".129" = load i64, i64* %"pi_b"
  %".130" = icmp slt i64 %".127", %".129"
  %".131" = and i1 %".128", %".130"
  br i1 %".131", label %"pi_dig_acc", label %"pi_end_chk"
pi_dig_acc:
  store i1 1, i1* %"pi_pv"
  %".134" = load i64, i64* %"pi_d"
  %".135" = add i64 %".134", 1
  store i64 %".135", i64* %"pi_d"
  %".137" = load i1, i1* %"pi_z0"
  %".138" = icmp ne i64 %".127", 0
  %".139" = and i1 %".137", %".138"
  br i1 %".139", label %"pi_bad", label %"pi_dig_ov"
pi_dig_ov:
  %".141" = load i1, i1* %"pi_ov"
  br i1 %".141", label %"pi_dig_adv", label %"pi_dig_lim"
pi_dig_lim:
  %".143" = load i1, i1* %"pi_ng"
  %".144" = select  i1 %".143", i64 -9223372036854775808, i64 9223372036854775807
  %".145" = sub i64 %".144", %".127"
  %".146" = load i64, i64* %"pi_b"
  %".147" = udiv i64 %".145", %".146"
  %".148" = load i64, i64* %"pi_v"
  %".149" = icmp ugt i64 %".148", %".147"
  br i1 %".149", label %"pi_dig_setov", label %"pi_dig_sto"
pi_dig_setov:
  store i1 1, i1* %"pi_ov"
  br label %"pi_dig_adv"
pi_dig_sto:
  %".153" = load i64, i64* %"pi_v"
  %".154" = load i64, i64* %"pi_b"
  %".155" = mul i64 %".153", %".154"
  %".156" = add i64 %".155", %".127"
  store i64 %".156", i64* %"pi_v"
  br label %"pi_dig_adv"
pi_dig_adv:
  %".159" = load i64, i64* %"pi_i"
  %".160" = add i64 %".159", 1
  store i64 %".160", i64* %"pi_i"
  br label %"pi_dig_head"
pi_end_chk:
  %".163" = load i64, i64* %"pi_d"
  %".164" = icmp eq i64 %".163", 0
  %".165" = load i1, i1* %"pi_pv"
  %".166" = xor i1 %".165", -1
  %".167" = or i1 %".164", %".166"
  br i1 %".167", label %"pi_bad", label %"pi_ws2"
pi_ws2:
  %".169" = load i64, i64* %"pi_i"
  %".170" = icmp slt i64 %".169", %".7"
  br i1 %".170", label %"pi_ws2_chk", label %"pi_tail"
pi_ws2_chk:
  %".172" = load i64, i64* %"pi_i"
  %".173" = getelementptr i8, i8* %".9", i64 %".172"
  %".174" = load i8, i8* %".173"
  %".175" = call i1 @"rawstr_byte_is_space"(i8 %".174")
  br i1 %".175", label %"pi_ws2_body", label %"pi_tail"
pi_ws2_body:
  %".177" = load i64, i64* %"pi_i"
  %".178" = add i64 %".177", 1
  store i64 %".178", i64* %"pi_i"
  br label %"pi_ws2"
pi_tail:
  %".181" = load i64, i64* %"pi_i"
  %".182" = icmp eq i64 %".181", %".7"
  br i1 %".182", label %"pi_fin_ov", label %"pi_bad"
pi_fin_ov:
  %".184" = load i1, i1* %"pi_ov"
  br i1 %".184", label %"pi_too_big", label %"pi_fin_sel"
pi_fin_sel:
  %".186" = load i1, i1* %"pi_ng"
  br i1 %".186", label %"pi_fin_neg", label %"pi_fin_ok"
pi_fin_neg:
  %".188" = load i64, i64* %"pi_v"
  %".189" = sub i64 0, %".188"
  store i64 %".189", i64* %".3"
  ret i32 0
pi_fin_ok:
  %".192" = load i64, i64* %"pi_v"
  store i64 %".192", i64* %".3"
  ret i32 0
}

define i64 @"rawstr_copy_digits"(i8* %".1", i64 %".2", i64* %".3", i8* %".4", i64* %".5")
{
entry:
  %"cd_c" = alloca i64
  store i64 0, i64* %"cd_c"
  br label %"cd_head"
cd_head:
  %".9" = load i64, i64* %".3"
  %".10" = icmp slt i64 %".9", %".2"
  br i1 %".10", label %"cd_body", label %"cd_done"
cd_body:
  %".12" = load i64, i64* %".3"
  %".13" = getelementptr i8, i8* %".1", i64 %".12"
  %".14" = load i8, i8* %".13"
  %".15" = icmp sle i8 48, %".14"
  %".16" = icmp sle i8 %".14", 57
  %".17" = and i1 %".15", %".16"
  br i1 %".17", label %"cd_digit", label %"cd_und"
cd_digit:
  %".19" = load i64, i64* %".5"
  %".20" = getelementptr i8, i8* %".4", i64 %".19"
  store i8 %".14", i8* %".20"
  %".22" = add i64 %".19", 1
  store i64 %".22", i64* %".5"
  %".24" = load i64, i64* %".3"
  %".25" = add i64 %".24", 1
  store i64 %".25", i64* %".3"
  %".27" = load i64, i64* %"cd_c"
  %".28" = add i64 %".27", 1
  store i64 %".28", i64* %"cd_c"
  br label %"cd_head"
cd_und:
  %".31" = load i64, i64* %"cd_c"
  %".32" = icmp sgt i64 %".31", 0
  %".33" = icmp eq i8 %".14", 95
  %".34" = and i1 %".33", %".32"
  br i1 %".34", label %"cd_und_p", label %"cd_done"
cd_und_p:
  %".36" = load i64, i64* %".3"
  %".37" = add i64 %".36", 1
  %".38" = icmp slt i64 %".37", %".2"
  br i1 %".38", label %"cd_und_n", label %"cd_done"
cd_und_n:
  %".40" = load i64, i64* %".3"
  %".41" = add i64 %".40", 1
  %".42" = getelementptr i8, i8* %".1", i64 %".41"
  %".43" = load i8, i8* %".42"
  %".44" = icmp sle i8 48, %".43"
  %".45" = icmp sle i8 %".43", 57
  %".46" = and i1 %".44", %".45"
  br i1 %".46", label %"cd_skip", label %"cd_done"
cd_skip:
  %".48" = load i64, i64* %".3"
  %".49" = add i64 %".48", 1
  store i64 %".49", i64* %".3"
  br label %"cd_head"
cd_done:
  %".52" = load i64, i64* %"cd_c"
  ret i64 %".52"
}

define i32 @"rawstr_parse_float"(i8* %".1", double* %".2")
{
entry:
  %".4" = bitcast i8* %".1" to {i64, i64, i8*, i64}*
  %".5" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".4", i32 0, i32 0
  %".6" = load i64, i64* %".5"
  %".7" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".4", i32 0, i32 2
  %".8" = load i8*, i8** %".7"
  %"pf_i" = alloca i64
  %"pf_o" = alloca i64
  %"pf_r1" = alloca i64
  %"pf_r2" = alloca i64
  %"pf_r3" = alloca i64
  store i64 0, i64* %"pf_i"
  store i64 0, i64* %"pf_o"
  store i64 0, i64* %"pf_r1"
  store i64 0, i64* %"pf_r2"
  store i64 0, i64* %"pf_r3"
  %".14" = add i64 %".6", 1
  %".15" = call i8* @"malloc"(i64 %".14")
  br label %"pf_ws1"
pf_bad:
  call void @"free"(i8* %".15")
  ret i32 1
pf_ws1:
  %".17" = load i64, i64* %"pf_i"
  %".18" = icmp slt i64 %".17", %".6"
  br i1 %".18", label %"pf_ws1_chk", label %"pf_sg_chk"
pf_ws1_chk:
  %".20" = load i64, i64* %"pf_i"
  %".21" = getelementptr i8, i8* %".8", i64 %".20"
  %".22" = load i8, i8* %".21"
  %".23" = call i1 @"rawstr_byte_is_space"(i8 %".22")
  br i1 %".23", label %"pf_ws1_body", label %"pf_sg_chk"
pf_ws1_body:
  %".25" = load i64, i64* %"pf_i"
  %".26" = add i64 %".25", 1
  store i64 %".26", i64* %"pf_i"
  br label %"pf_ws1"
pf_sg_chk:
  %".29" = load i64, i64* %"pf_i"
  %".30" = icmp slt i64 %".29", %".6"
  br i1 %".30", label %"pf_sg_l", label %"pf_sp_chk"
pf_sg_l:
  %".32" = load i64, i64* %"pf_i"
  %".33" = getelementptr i8, i8* %".8", i64 %".32"
  %".34" = load i8, i8* %".33"
  %".35" = icmp eq i8 %".34", 43
  %".36" = icmp eq i8 %".34", 45
  %".37" = or i1 %".35", %".36"
  br i1 %".37", label %"pf_sg_st", label %"pf_sp_chk"
pf_sg_st:
  %".39" = load i64, i64* %"pf_o"
  %".40" = getelementptr i8, i8* %".15", i64 %".39"
  store i8 %".34", i8* %".40"
  %".42" = add i64 %".39", 1
  store i64 %".42", i64* %"pf_o"
  %".44" = load i64, i64* %"pf_i"
  %".45" = add i64 %".44", 1
  store i64 %".45", i64* %"pf_i"
  br label %"pf_sp_chk"
pf_sp_chk:
  %".48" = load i64, i64* %"pf_i"
  %".49" = icmp slt i64 %".48", %".6"
  br i1 %".49", label %"pf_sp_l1", label %"pf_int"
pf_sp_l1:
  %".51" = load i64, i64* %"pf_i"
  %".52" = getelementptr i8, i8* %".8", i64 %".51"
  %".53" = load i8, i8* %".52"
  %".54" = or i8 %".53", 32
  %".55" = icmp eq i8 %".54", 105
  %".56" = icmp eq i8 %".54", 110
  %".57" = or i1 %".55", %".56"
  br i1 %".57", label %"pf_sp_l2", label %"pf_int"
pf_sp_l2:
  %".59" = load i64, i64* %"pf_i"
  %".60" = add i64 %".59", 2
  %".61" = icmp slt i64 %".60", %".6"
  br i1 %".61", label %"pf_sp_l3", label %"pf_int"
pf_sp_l3:
  %".63" = load i64, i64* %"pf_i"
  %".64" = add i64 %".63", 1
  %".65" = getelementptr i8, i8* %".8", i64 %".64"
  %".66" = load i8, i8* %".65"
  %".67" = or i8 %".66", 32
  %".68" = load i64, i64* %"pf_i"
  %".69" = add i64 %".68", 2
  %".70" = getelementptr i8, i8* %".8", i64 %".69"
  %".71" = load i8, i8* %".70"
  %".72" = or i8 %".71", 32
  %".73" = icmp eq i8 %".54", 105
  %".74" = icmp eq i8 %".67", 110
  %".75" = and i1 %".73", %".74"
  %".76" = icmp eq i8 %".72", 102
  %".77" = and i1 %".75", %".76"
  %".78" = icmp eq i8 %".54", 110
  %".79" = icmp eq i8 %".67", 97
  %".80" = and i1 %".78", %".79"
  %".81" = icmp eq i8 %".72", 110
  %".82" = and i1 %".80", %".81"
  br i1 %".77", label %"pf_do_inf", label %"pf_nan_chk"
pf_nan_chk:
  br i1 %".82", label %"pf_do_nan", label %"pf_int"
pf_do_inf:
  %".85" = load i64, i64* %"pf_o"
  %".86" = getelementptr i8, i8* %".15", i64 %".85"
  %".87" = load i64, i64* %"pf_i"
  %".88" = getelementptr i8, i8* %".8", i64 %".87"
  call void @"llvm.memcpy.p0i8.p0i8.i64"(i8* %".86", i8* %".88", i64 3, i1 0)
  %".90" = load i64, i64* %"pf_o"
  %".91" = add i64 %".90", 3
  store i64 %".91", i64* %"pf_o"
  %".93" = load i64, i64* %"pf_i"
  %".94" = add i64 %".93", 3
  store i64 %".94", i64* %"pf_i"
  br label %"pf_in_chk"
pf_do_nan:
  %".97" = load i64, i64* %"pf_o"
  %".98" = getelementptr i8, i8* %".15", i64 %".97"
  %".99" = load i64, i64* %"pf_i"
  %".100" = getelementptr i8, i8* %".8", i64 %".99"
  call void @"llvm.memcpy.p0i8.p0i8.i64"(i8* %".98", i8* %".100", i64 3, i1 0)
  %".102" = load i64, i64* %"pf_o"
  %".103" = add i64 %".102", 3
  store i64 %".103", i64* %"pf_o"
  %".105" = load i64, i64* %"pf_i"
  %".106" = add i64 %".105", 3
  store i64 %".106", i64* %"pf_i"
  br label %"pf_ws2"
pf_in_chk:
  %".109" = load i64, i64* %"pf_i"
  %".110" = add i64 %".109", 4
  %".111" = icmp slt i64 %".110", %".6"
  br i1 %".111", label %"pf_in_1", label %"pf_ws2"
pf_in_1:
  %".113" = load i64, i64* %"pf_i"
  %".114" = add i64 %".113", 0
  %".115" = getelementptr i8, i8* %".8", i64 %".114"
  %".116" = load i8, i8* %".115"
  %".117" = or i8 %".116", 32
  %".118" = icmp eq i8 %".117", 105
  br i1 %".118", label %"pf_in_2", label %"pf_ws2"
pf_in_2:
  %".120" = load i64, i64* %"pf_i"
  %".121" = add i64 %".120", 1
  %".122" = getelementptr i8, i8* %".8", i64 %".121"
  %".123" = load i8, i8* %".122"
  %".124" = or i8 %".123", 32
  %".125" = icmp eq i8 %".124", 110
  br i1 %".125", label %"pf_in_3", label %"pf_ws2"
pf_in_3:
  %".127" = load i64, i64* %"pf_i"
  %".128" = add i64 %".127", 2
  %".129" = getelementptr i8, i8* %".8", i64 %".128"
  %".130" = load i8, i8* %".129"
  %".131" = or i8 %".130", 32
  %".132" = icmp eq i8 %".131", 105
  br i1 %".132", label %"pf_in_4", label %"pf_ws2"
pf_in_4:
  %".134" = load i64, i64* %"pf_i"
  %".135" = add i64 %".134", 3
  %".136" = getelementptr i8, i8* %".8", i64 %".135"
  %".137" = load i8, i8* %".136"
  %".138" = or i8 %".137", 32
  %".139" = icmp eq i8 %".138", 116
  br i1 %".139", label %"pf_in_5", label %"pf_ws2"
pf_in_5:
  %".141" = load i64, i64* %"pf_i"
  %".142" = add i64 %".141", 4
  %".143" = getelementptr i8, i8* %".8", i64 %".142"
  %".144" = load i8, i8* %".143"
  %".145" = or i8 %".144", 32
  %".146" = icmp eq i8 %".145", 121
  br i1 %".146", label %"pf_in_yes", label %"pf_ws2"
pf_in_yes:
  %".148" = load i64, i64* %"pf_o"
  %".149" = getelementptr i8, i8* %".15", i64 %".148"
  %".150" = load i64, i64* %"pf_i"
  %".151" = getelementptr i8, i8* %".8", i64 %".150"
  call void @"llvm.memcpy.p0i8.p0i8.i64"(i8* %".149", i8* %".151", i64 5, i1 0)
  %".153" = load i64, i64* %"pf_o"
  %".154" = add i64 %".153", 5
  store i64 %".154", i64* %"pf_o"
  %".156" = load i64, i64* %"pf_i"
  %".157" = add i64 %".156", 5
  store i64 %".157", i64* %"pf_i"
  br label %"pf_ws2"
pf_int:
  %".160" = call i64 @"rawstr_copy_digits"(i8* %".8", i64 %".6", i64* %"pf_i", i8* %".15", i64* %"pf_o")
  store i64 %".160", i64* %"pf_r1"
  br label %"pf_dot_chk"
pf_dot_chk:
  %".163" = load i64, i64* %"pf_i"
  %".164" = icmp slt i64 %".163", %".6"
  br i1 %".164", label %"pf_dot_l", label %"pf_man_chk"
pf_dot_l:
  %".166" = load i64, i64* %"pf_i"
  %".167" = getelementptr i8, i8* %".8", i64 %".166"
  %".168" = load i8, i8* %".167"
  %".169" = icmp eq i8 %".168", 46
  br i1 %".169", label %"pf_dot_st", label %"pf_man_chk"
pf_dot_st:
  %".171" = load i64, i64* %"pf_o"
  %".172" = getelementptr i8, i8* %".15", i64 %".171"
  store i8 46, i8* %".172"
  %".174" = add i64 %".171", 1
  store i64 %".174", i64* %"pf_o"
  %".176" = load i64, i64* %"pf_i"
  %".177" = add i64 %".176", 1
  store i64 %".177", i64* %"pf_i"
  %".179" = call i64 @"rawstr_copy_digits"(i8* %".8", i64 %".6", i64* %"pf_i", i8* %".15", i64* %"pf_o")
  store i64 %".179", i64* %"pf_r2"
  br label %"pf_man_chk"
pf_man_chk:
  %".182" = load i64, i64* %"pf_r1"
  %".183" = load i64, i64* %"pf_r2"
  %".184" = add i64 %".182", %".183"
  %".185" = icmp eq i64 %".184", 0
  br i1 %".185", label %"pf_bad", label %"pf_exp_chk"
pf_exp_chk:
  %".187" = load i64, i64* %"pf_i"
  %".188" = icmp slt i64 %".187", %".6"
  br i1 %".188", label %"pf_exp_l", label %"pf_ws2"
pf_exp_l:
  %".190" = load i64, i64* %"pf_i"
  %".191" = getelementptr i8, i8* %".8", i64 %".190"
  %".192" = load i8, i8* %".191"
  %".193" = or i8 %".192", 32
  %".194" = icmp eq i8 %".193", 101
  br i1 %".194", label %"pf_exp_st", label %"pf_ws2"
pf_exp_st:
  %".196" = load i64, i64* %"pf_o"
  %".197" = getelementptr i8, i8* %".15", i64 %".196"
  store i8 %".192", i8* %".197"
  %".199" = add i64 %".196", 1
  store i64 %".199", i64* %"pf_o"
  %".201" = load i64, i64* %"pf_i"
  %".202" = add i64 %".201", 1
  store i64 %".202", i64* %"pf_i"
  br label %"pf_exp_sg"
pf_exp_sg:
  %".205" = load i64, i64* %"pf_i"
  %".206" = icmp slt i64 %".205", %".6"
  br i1 %".206", label %"pf_exp_sg_l", label %"pf_exp_run"
pf_exp_sg_l:
  %".208" = load i64, i64* %"pf_i"
  %".209" = getelementptr i8, i8* %".8", i64 %".208"
  %".210" = load i8, i8* %".209"
  %".211" = icmp eq i8 %".210", 43
  %".212" = icmp eq i8 %".210", 45
  %".213" = or i1 %".211", %".212"
  br i1 %".213", label %"pf_exp_sg_st", label %"pf_exp_run"
pf_exp_sg_st:
  %".215" = load i64, i64* %"pf_o"
  %".216" = getelementptr i8, i8* %".15", i64 %".215"
  store i8 %".210", i8* %".216"
  %".218" = add i64 %".215", 1
  store i64 %".218", i64* %"pf_o"
  %".220" = load i64, i64* %"pf_i"
  %".221" = add i64 %".220", 1
  store i64 %".221", i64* %"pf_i"
  br label %"pf_exp_run"
pf_exp_run:
  %".224" = call i64 @"rawstr_copy_digits"(i8* %".8", i64 %".6", i64* %"pf_i", i8* %".15", i64* %"pf_o")
  store i64 %".224", i64* %"pf_r3"
  %".226" = load i64, i64* %"pf_r3"
  %".227" = icmp eq i64 %".226", 0
  br i1 %".227", label %"pf_bad", label %"pf_ws2"
pf_ws2:
  %".229" = load i64, i64* %"pf_i"
  %".230" = icmp slt i64 %".229", %".6"
  br i1 %".230", label %"pf_ws2_chk", label %"pf_tail"
pf_ws2_chk:
  %".232" = load i64, i64* %"pf_i"
  %".233" = getelementptr i8, i8* %".8", i64 %".232"
  %".234" = load i8, i8* %".233"
  %".235" = call i1 @"rawstr_byte_is_space"(i8 %".234")
  br i1 %".235", label %"pf_ws2_body", label %"pf_tail"
pf_ws2_body:
  %".237" = load i64, i64* %"pf_i"
  %".238" = add i64 %".237", 1
  store i64 %".238", i64* %"pf_i"
  br label %"pf_ws2"
pf_tail:
  %".241" = load i64, i64* %"pf_i"
  %".242" = icmp eq i64 %".241", %".6"
  br i1 %".242", label %"pf_fin", label %"pf_bad"
pf_fin:
  %".244" = load i64, i64* %"pf_o"
  %".245" = getelementptr i8, i8* %".15", i64 %".244"
  store i8 0, i8* %".245"
  %".247" = call double @"strtod"(i8* %".15", i8** null)
  call void @"free"(i8* %".15")
  store double %".247", double* %".2"
  ret i32 0
}

define i1 @"str_starts_with"({i32, i8*}* %".1", {i32, i8*}* %".2")
{
entry:
  %".4" = getelementptr [11 x i8], [11 x i8]* @"str.startswith", i32 0, i32 0
  call void @"pyobj_require_tag"({i32, i8*}* %".1", i64 4, i8* %".4")
  call void @"pyobj_str_arg"({i32, i8*}* %".2")
  %".7" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".8" = load i8*, i8** %".7"
  %".9" = bitcast i8* %".8" to {i32, i8*}*
  %".10" = getelementptr {i32, i8*}, {i32, i8*}* %".9", i32 0, i32 0
  %".11" = load i32, i32* %".10"
  %".12" = getelementptr {i32, i8*}, {i32, i8*}* %".9", i32 0, i32 1
  %".13" = load i8*, i8** %".12"
  %".14" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 1
  %".15" = load i8*, i8** %".14"
  %".16" = bitcast i8* %".15" to {i32, i8*}*
  %".17" = getelementptr {i32, i8*}, {i32, i8*}* %".16", i32 0, i32 0
  %".18" = load i32, i32* %".17"
  %".19" = getelementptr {i32, i8*}, {i32, i8*}* %".16", i32 0, i32 1
  %".20" = load i8*, i8** %".19"
  %".21" = sext i32 %".11" to i64
  %".22" = sext i32 %".18" to i64
  %"boxed_affix_s" = alloca {i64, i64, i8*, i64}
  %".23" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %"boxed_affix_s", i32 0, i32 0
  store i64 %".21", i64* %".23"
  %".25" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %"boxed_affix_s", i32 0, i32 1
  store i64 %".21", i64* %".25"
  %".27" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %"boxed_affix_s", i32 0, i32 2
  store i8* %".13", i8** %".27"
  %".29" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %"boxed_affix_s", i32 0, i32 3
  store i64 %".21", i64* %".29"
  %".31" = bitcast {i64, i64, i8*, i64}* %"boxed_affix_s" to i8*
  %".32" = call i1 @"rawstr_starts_with"(i8* %".31", i8* %".20", i64 %".22")
  ret i1 %".32"
}

@"str.startswith" = constant [11 x i8] c"startswith\00"
define i1 @"str_ends_with"({i32, i8*}* %".1", {i32, i8*}* %".2")
{
entry:
  %".4" = getelementptr [9 x i8], [9 x i8]* @"str.endswith", i32 0, i32 0
  call void @"pyobj_require_tag"({i32, i8*}* %".1", i64 4, i8* %".4")
  call void @"pyobj_str_arg"({i32, i8*}* %".2")
  %".7" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".8" = load i8*, i8** %".7"
  %".9" = bitcast i8* %".8" to {i32, i8*}*
  %".10" = getelementptr {i32, i8*}, {i32, i8*}* %".9", i32 0, i32 0
  %".11" = load i32, i32* %".10"
  %".12" = getelementptr {i32, i8*}, {i32, i8*}* %".9", i32 0, i32 1
  %".13" = load i8*, i8** %".12"
  %".14" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 1
  %".15" = load i8*, i8** %".14"
  %".16" = bitcast i8* %".15" to {i32, i8*}*
  %".17" = getelementptr {i32, i8*}, {i32, i8*}* %".16", i32 0, i32 0
  %".18" = load i32, i32* %".17"
  %".19" = getelementptr {i32, i8*}, {i32, i8*}* %".16", i32 0, i32 1
  %".20" = load i8*, i8** %".19"
  %".21" = sext i32 %".11" to i64
  %".22" = sext i32 %".18" to i64
  %"boxed_affix_s" = alloca {i64, i64, i8*, i64}
  %".23" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %"boxed_affix_s", i32 0, i32 0
  store i64 %".21", i64* %".23"
  %".25" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %"boxed_affix_s", i32 0, i32 1
  store i64 %".21", i64* %".25"
  %".27" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %"boxed_affix_s", i32 0, i32 2
  store i8* %".13", i8** %".27"
  %".29" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %"boxed_affix_s", i32 0, i32 3
  store i64 %".21", i64* %".29"
  %".31" = bitcast {i64, i64, i8*, i64}* %"boxed_affix_s" to i8*
  %".32" = call i1 @"rawstr_ends_with"(i8* %".31", i8* %".20", i64 %".22")
  ret i1 %".32"
}

@"str.endswith" = constant [9 x i8] c"endswith\00"
define i1 @"rawstr_isdigit"(i8* %".1")
{
entry:
  %".3" = bitcast i8* %".1" to {i64, i64, i8*, i64}*
  %".4" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".3", i32 0, i32 0
  %".5" = load i64, i64* %".4"
  %".6" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".3", i32 0, i32 2
  %".7" = load i8*, i8** %".6"
  %"cls_i" = alloca i64
  store i64 0, i64* %"cls_i"
  %".9" = icmp eq i64 %".5", 0
  br i1 %".9", label %"cls_fail", label %"cls_cond"
cls_cond:
  %".11" = load i64, i64* %"cls_i"
  %".12" = icmp slt i64 %".11", %".5"
  br i1 %".12", label %"cls_body", label %"cls_done"
cls_body:
  %".14" = getelementptr i8, i8* %".7", i64 %".11"
  %".15" = load i8, i8* %".14"
  %".16" = icmp sge i8 %".15", 48
  %".17" = icmp sle i8 %".15", 57
  %".18" = and i1 %".16", %".17"
  br i1 %".18", label %"cls_ok", label %"cls_fail"
cls_fail:
  ret i1 0
cls_done:
  ret i1 1
cls_ok:
  %".20" = add i64 %".11", 1
  store i64 %".20", i64* %"cls_i"
  br label %"cls_cond"
}

define i1 @"rawstr_isalpha"(i8* %".1")
{
entry:
  %".3" = bitcast i8* %".1" to {i64, i64, i8*, i64}*
  %".4" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".3", i32 0, i32 0
  %".5" = load i64, i64* %".4"
  %".6" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".3", i32 0, i32 2
  %".7" = load i8*, i8** %".6"
  %"cls_i" = alloca i64
  store i64 0, i64* %"cls_i"
  %".9" = icmp eq i64 %".5", 0
  br i1 %".9", label %"cls_fail", label %"cls_cond"
cls_cond:
  %".11" = load i64, i64* %"cls_i"
  %".12" = icmp slt i64 %".11", %".5"
  br i1 %".12", label %"cls_body", label %"cls_done"
cls_body:
  %".14" = getelementptr i8, i8* %".7", i64 %".11"
  %".15" = load i8, i8* %".14"
  %".16" = or i8 %".15", 32
  %".17" = icmp sge i8 %".16", 97
  %".18" = icmp sle i8 %".16", 122
  %".19" = and i1 %".17", %".18"
  %".20" = and i8 %".15", 128
  %".21" = icmp ne i8 %".20", 0
  %".22" = or i1 %".19", %".21"
  br i1 %".22", label %"cls_ok", label %"cls_fail"
cls_fail:
  ret i1 0
cls_done:
  ret i1 1
cls_ok:
  %".24" = add i64 %".11", 1
  store i64 %".24", i64* %"cls_i"
  br label %"cls_cond"
}

define i1 @"rawstr_isspace"(i8* %".1")
{
entry:
  %".3" = bitcast i8* %".1" to {i64, i64, i8*, i64}*
  %".4" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".3", i32 0, i32 0
  %".5" = load i64, i64* %".4"
  %".6" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".3", i32 0, i32 2
  %".7" = load i8*, i8** %".6"
  %"cls_i" = alloca i64
  store i64 0, i64* %"cls_i"
  %".9" = icmp eq i64 %".5", 0
  br i1 %".9", label %"cls_fail", label %"cls_cond"
cls_cond:
  %".11" = load i64, i64* %"cls_i"
  %".12" = icmp slt i64 %".11", %".5"
  br i1 %".12", label %"cls_body", label %"cls_done"
cls_body:
  %".14" = getelementptr i8, i8* %".7", i64 %".11"
  %".15" = load i8, i8* %".14"
  %".16" = icmp eq i8 %".15", 32
  %".17" = icmp sge i8 %".15", 9
  %".18" = icmp sle i8 %".15", 13
  %".19" = and i1 %".17", %".18"
  %".20" = or i1 %".16", %".19"
  br i1 %".20", label %"cls_ok", label %"cls_fail"
cls_fail:
  ret i1 0
cls_done:
  ret i1 1
cls_ok:
  %".22" = add i64 %".11", 1
  store i64 %".22", i64* %"cls_i"
  br label %"cls_cond"
}

define i8* @"rawstr_split_ws"(i8* %".1")
{
entry:
  %".3" = bitcast i8* %".1" to {i64, i64, i8*, i64}*
  %".4" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".3", i32 0, i32 2
  %".5" = load i8*, i8** %".4"
  %".6" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".3", i32 0, i32 0
  %".7" = load i64, i64* %".6"
  %".8" = call i8* @"rawlist_new"(i64 8)
  %"sw_i" = alloca i64
  %"sw_start" = alloca i64
  store i64 0, i64* %"sw_i"
  store i64 0, i64* %"sw_start"
  br label %"sw_cond"
sw_cond:
  %".12" = load i64, i64* %"sw_i"
  %".13" = icmp slt i64 %".12", %".7"
  br i1 %".13", label %"sw_body", label %"sw_tail"
sw_body:
  %".15" = load i64, i64* %"sw_i"
  %".16" = getelementptr i8, i8* %".5", i64 %".15"
  %".17" = load i8, i8* %".16"
  %".18" = icmp eq i8 %".17", 32
  %".19" = icmp sge i8 %".17", 9
  %".20" = icmp sle i8 %".17", 13
  %".21" = and i1 %".19", %".20"
  %".22" = or i1 %".18", %".21"
  br i1 %".22", label %"sw_ws", label %"sw_adv"
sw_ws:
  %".24" = load i64, i64* %"sw_start"
  %".25" = icmp slt i64 %".24", %".15"
  br i1 %".25", label %"sw_push", label %"sw_skip"
sw_push:
  %".27" = load i64, i64* %"sw_start"
  %".28" = getelementptr i8, i8* %".5", i64 %".27"
  %".29" = load i64, i64* %"sw_start"
  %".30" = sub i64 %".15", %".29"
  %".31" = call i8* @"rawstr_new_copy"(i8* %".28", i64 %".30")
  %".32" = call i64 @"rawlist_str_push"(i8* %".8", i8* %".31")
  call void @"rawstr_free"(i8* %".31")
  br label %"sw_skip"
sw_skip:
  %".35" = add i64 %".15", 1
  store i64 %".35", i64* %"sw_i"
  %".37" = add i64 %".15", 1
  store i64 %".37", i64* %"sw_start"
  br label %"sw_cond"
sw_adv:
  %".40" = add i64 %".15", 1
  store i64 %".40", i64* %"sw_i"
  br label %"sw_cond"
sw_tail:
  %".43" = load i64, i64* %"sw_start"
  %".44" = icmp slt i64 %".43", %".7"
  br i1 %".44", label %"sw_tail_push", label %"sw_done"
sw_tail_push:
  %".46" = getelementptr i8, i8* %".5", i64 %".43"
  %".47" = sub i64 %".7", %".43"
  %".48" = call i8* @"rawstr_new_copy"(i8* %".46", i64 %".47")
  %".49" = call i64 @"rawlist_str_push"(i8* %".8", i8* %".48")
  call void @"rawstr_free"(i8* %".48")
  br label %"sw_done"
sw_done:
  ret i8* %".8"
}

define i8* @"rawstr_split_sep"(i8* %".1", i8* %".2", i64 %".3")
{
entry:
  %".5" = bitcast i8* %".1" to {i64, i64, i8*, i64}*
  %".6" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".5", i32 0, i32 2
  %".7" = load i8*, i8** %".6"
  %".8" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".5", i32 0, i32 0
  %".9" = load i64, i64* %".8"
  %".10" = icmp eq i64 %".3", 0
  br i1 %".10", label %"ss_panic", label %"ss_cond"
ss_panic:
  %".12" = getelementptr [28 x i8], [28 x i8]* @"str.ValueError_3a_20empty_20separator", i32 0, i32 0
  call void @"silu_panic"(i8* %".12")
  unreachable
ss_cond:
  %".15" = call i8* @"rawlist_new"(i64 8)
  %"ss_i" = alloca i64
  %"ss_start" = alloca i64
  %"ss_j" = alloca i64
  store i64 0, i64* %"ss_i"
  store i64 0, i64* %"ss_start"
  br label %"ss_try"
ss_try:
  %".19" = load i64, i64* %"ss_i"
  %".20" = add i64 %".19", %".3"
  %".21" = icmp sle i64 %".20", %".9"
  br i1 %".21", label %"ss_mcond", label %"ss_tail"
ss_mcond:
  store i64 0, i64* %"ss_j"
  br label %"ss_mbody"
ss_mbody:
  %".25" = load i64, i64* %"ss_j"
  %".26" = icmp slt i64 %".25", %".3"
  br i1 %".26", label %"ss_mcmp", label %"ss_match"
ss_mcmp:
  %".28" = load i64, i64* %"ss_i"
  %".29" = add i64 %".28", %".25"
  %".30" = getelementptr i8, i8* %".7", i64 %".29"
  %".31" = load i8, i8* %".30"
  %".32" = getelementptr i8, i8* %".2", i64 %".25"
  %".33" = load i8, i8* %".32"
  %".34" = icmp eq i8 %".31", %".33"
  br i1 %".34", label %"ss_mnext", label %"ss_adv"
ss_mnext:
  %".36" = add i64 %".25", 1
  store i64 %".36", i64* %"ss_j"
  br label %"ss_mbody"
ss_match:
  %".39" = load i64, i64* %"ss_i"
  %".40" = load i64, i64* %"ss_start"
  %".41" = getelementptr i8, i8* %".7", i64 %".40"
  %".42" = load i64, i64* %"ss_start"
  %".43" = sub i64 %".39", %".42"
  %".44" = call i8* @"rawstr_new_copy"(i8* %".41", i64 %".43")
  %".45" = call i64 @"rawlist_str_push"(i8* %".15", i8* %".44")
  call void @"rawstr_free"(i8* %".44")
  %".47" = add i64 %".39", %".3"
  store i64 %".47", i64* %"ss_i"
  store i64 %".47", i64* %"ss_start"
  br label %"ss_try"
ss_adv:
  %".51" = load i64, i64* %"ss_i"
  %".52" = add i64 %".51", 1
  store i64 %".52", i64* %"ss_i"
  br label %"ss_try"
ss_tail:
  %".55" = load i64, i64* %"ss_start"
  %".56" = getelementptr i8, i8* %".7", i64 %".55"
  %".57" = load i64, i64* %"ss_start"
  %".58" = sub i64 %".9", %".57"
  %".59" = call i8* @"rawstr_new_copy"(i8* %".56", i64 %".58")
  %".60" = call i64 @"rawlist_str_push"(i8* %".15", i8* %".59")
  call void @"rawstr_free"(i8* %".59")
  ret i8* %".15"
}

@"str.ValueError_3a_20empty_20separator" = constant [28 x i8] c"ValueError: empty separator\00"
define i8* @"rawstr_replace"(i8* %".1", i8* %".2", i64 %".3", i8* %".4", i64 %".5")
{
entry:
  %".7" = bitcast i8* %".1" to {i64, i64, i8*, i64}*
  %".8" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".7", i32 0, i32 2
  %".9" = load i8*, i8** %".8"
  %".10" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".7", i32 0, i32 0
  %".11" = load i64, i64* %".10"
  %".12" = icmp eq i64 %".3", 0
  br i1 %".12", label %"rp_empty", label %"rp_init"
rp_empty:
  %".14" = call i8* @"rawstr_new_copy"(i8* %".4", i64 %".5")
  %"rp_eacc" = alloca i8*
  store i8* %".14", i8** %"rp_eacc"
  %"rp_ei" = alloca i64
  %"rp_eseg" = alloca i64
  store i64 0, i64* %"rp_ei"
  store i64 0, i64* %"rp_eseg"
  br label %"rp_lcond"
rp_init:
  %".54" = call i8* @"rawstr_new_copy"(i8* %".9", i64 0)
  %"rp_acc" = alloca i8*
  store i8* %".54", i8** %"rp_acc"
  %"rp_i" = alloca i64
  %"rp_start" = alloca i64
  %"rp_j" = alloca i64
  store i64 0, i64* %"rp_i"
  store i64 0, i64* %"rp_start"
  br label %"rp_cond"
rp_cond:
  %".59" = load i64, i64* %"rp_i"
  %".60" = add i64 %".59", %".3"
  %".61" = icmp sle i64 %".60", %".11"
  br i1 %".61", label %"rp_mcond", label %"rp_tail"
rp_mcond:
  store i64 0, i64* %"rp_j"
  br label %"rp_mbody"
rp_mbody:
  %".65" = load i64, i64* %"rp_j"
  %".66" = icmp slt i64 %".65", %".3"
  br i1 %".66", label %"rp_mcmp", label %"rp_match"
rp_mcmp:
  %".68" = load i64, i64* %"rp_i"
  %".69" = add i64 %".68", %".65"
  %".70" = getelementptr i8, i8* %".9", i64 %".69"
  %".71" = load i8, i8* %".70"
  %".72" = getelementptr i8, i8* %".2", i64 %".65"
  %".73" = load i8, i8* %".72"
  %".74" = icmp eq i8 %".71", %".73"
  br i1 %".74", label %"rp_mnext", label %"rp_adv"
rp_mnext:
  %".76" = add i64 %".65", 1
  store i64 %".76", i64* %"rp_j"
  br label %"rp_mbody"
rp_match:
  %".79" = load i64, i64* %"rp_i"
  %".80" = load i64, i64* %"rp_start"
  %".81" = load i8*, i8** %"rp_acc"
  %".82" = getelementptr i8, i8* %".9", i64 %".80"
  %".83" = sub i64 %".79", %".80"
  %".84" = call i8* @"rawstr_new_copy"(i8* %".82", i64 %".83")
  %".85" = call i8* @"rawstr_concat"(i8* %".81", i8* %".84")
  call void @"rawstr_free"(i8* %".84")
  call void @"rawstr_free"(i8* %".81")
  %".88" = call i8* @"rawstr_new_copy"(i8* %".4", i64 %".5")
  %".89" = call i8* @"rawstr_concat"(i8* %".85", i8* %".88")
  call void @"rawstr_free"(i8* %".88")
  call void @"rawstr_free"(i8* %".85")
  store i8* %".89", i8** %"rp_acc"
  %".93" = add i64 %".79", %".3"
  store i64 %".93", i64* %"rp_i"
  store i64 %".93", i64* %"rp_start"
  br label %"rp_cond"
rp_adv:
  %".97" = load i64, i64* %"rp_i"
  %".98" = add i64 %".97", 1
  store i64 %".98", i64* %"rp_i"
  br label %"rp_cond"
rp_tail:
  %".101" = load i64, i64* %"rp_start"
  %".102" = load i8*, i8** %"rp_acc"
  %".103" = getelementptr i8, i8* %".9", i64 %".101"
  %".104" = sub i64 %".11", %".101"
  %".105" = call i8* @"rawstr_new_copy"(i8* %".103", i64 %".104")
  %".106" = call i8* @"rawstr_concat"(i8* %".102", i8* %".105")
  call void @"rawstr_free"(i8* %".105")
  call void @"rawstr_free"(i8* %".102")
  ret i8* %".106"
rp_lcond:
  %".19" = load i64, i64* %"rp_ei"
  %".20" = icmp slt i64 %".19", %".11"
  br i1 %".20", label %"rp_lbody", label %"rp_ltail"
rp_lbody:
  %".22" = load i64, i64* %"rp_ei"
  %".23" = getelementptr i8, i8* %".9", i64 %".22"
  %".24" = load i8, i8* %".23"
  %".25" = and i8 %".24", 192
  %".26" = icmp ne i8 %".25", 128
  %".27" = icmp eq i64 %".22", 0
  %".28" = xor i1 %".27", -1
  %".29" = and i1 %".26", %".28"
  br i1 %".29", label %"rp_lsep", label %"rp_ladv"
rp_lsep:
  %".31" = load i8*, i8** %"rp_eacc"
  %".32" = load i64, i64* %"rp_eseg"
  %".33" = getelementptr i8, i8* %".9", i64 %".32"
  %".34" = sub i64 %".22", %".32"
  %".35" = call i8* @"rawstr_append"(i8* %".31", i8* %".33", i64 %".34")
  %".36" = call i8* @"rawstr_append"(i8* %".31", i8* %".4", i64 %".5")
  store i64 %".22", i64* %"rp_eseg"
  br label %"rp_ladv"
rp_ladv:
  %".39" = load i64, i64* %"rp_ei"
  %".40" = add i64 %".39", 1
  store i64 %".40", i64* %"rp_ei"
  br label %"rp_lcond"
rp_ltail:
  %".43" = icmp eq i64 %".11", 0
  br i1 %".43", label %"rp_lfin", label %"rp_lapp"
rp_lapp:
  %".45" = load i8*, i8** %"rp_eacc"
  %".46" = load i64, i64* %"rp_eseg"
  %".47" = getelementptr i8, i8* %".9", i64 %".46"
  %".48" = sub i64 %".11", %".46"
  %".49" = call i8* @"rawstr_append"(i8* %".45", i8* %".47", i64 %".48")
  %".50" = call i8* @"rawstr_append"(i8* %".45", i8* %".4", i64 %".5")
  ret i8* %".45"
rp_lfin:
  %".52" = load i8*, i8** %"rp_eacc"
  ret i8* %".52"
}

define void @"rawstr_repr_escape"(i8* %".1", i8* %".2", i64 %".3", i1 %".4")
{
esc_entry:
  %".6" = getelementptr [17 x i8], [17 x i8]* @"str.0123456789abcdef", i32 0, i32 0
  %"esc_i" = alloca i64
  %"esc_run" = alloca i64
  %"esc_buf" = alloca [4 x i8]
  %".7" = bitcast [4 x i8]* %"esc_buf" to i8*
  store i64 0, i64* %"esc_i"
  store i64 0, i64* %"esc_run"
  br label %"esc_cond"
esc_cond:
  %".11" = load i64, i64* %"esc_i"
  %".12" = icmp slt i64 %".11", %".3"
  br i1 %".12", label %"esc_body", label %"esc_done"
esc_body:
  %".14" = getelementptr i8, i8* %".2", i64 %".11"
  %".15" = load i8, i8* %".14"
  %".16" = icmp eq i8 %".15", 92
  %".17" = icmp eq i8 %".15", 10
  %".18" = icmp eq i8 %".15", 13
  %".19" = icmp eq i8 %".15", 9
  %".20" = icmp eq i8 %".15", 39
  %".21" = xor i1 %".4", -1
  %".22" = and i1 %".20", %".21"
  %".23" = or i1 %".18", %".19"
  %".24" = or i1 %".17", %".23"
  %".25" = or i1 %".16", %".24"
  %".26" = or i1 %".25", %".22"
  br i1 %".26", label %"esc_pre_named", label %"esc_hex_chk"
esc_pre_named:
  %".28" = load i64, i64* %"esc_run"
  %".29" = icmp slt i64 %".28", %".11"
  br i1 %".29", label %"esc_flush_named", label %"esc_named"
esc_flush_named:
  %".31" = load i64, i64* %"esc_run"
  %".32" = getelementptr i8, i8* %".2", i64 %".31"
  %".33" = sub i64 %".11", %".31"
  %".34" = call i8* @"rawstr_append"(i8* %".1", i8* %".32", i64 %".33")
  br label %"esc_named"
esc_named:
  %".36" = select  i1 %".19", i8 116, i8 39
  %".37" = select  i1 %".18", i8 114, i8 %".36"
  %".38" = select  i1 %".17", i8 110, i8 %".37"
  %".39" = select  i1 %".16", i8 92, i8 %".38"
  %".40" = getelementptr i8, i8* %".7", i32 0
  store i8 92, i8* %".40"
  %".42" = getelementptr i8, i8* %".7", i32 1
  store i8 %".39", i8* %".42"
  %".44" = call i8* @"rawstr_append"(i8* %".1", i8* %".7", i64 2)
  %".45" = add i64 %".11", 1
  store i64 %".45", i64* %"esc_run"
  br label %"esc_adv"
esc_hex_chk:
  %".48" = icmp ult i8 %".15", 32
  %".49" = icmp eq i8 %".15", 127
  %".50" = or i1 %".48", %".49"
  br i1 %".50", label %"esc_pre_hex", label %"esc_plain"
esc_pre_hex:
  %".52" = load i64, i64* %"esc_run"
  %".53" = icmp slt i64 %".52", %".11"
  br i1 %".53", label %"esc_flush_hex", label %"esc_hex"
esc_flush_hex:
  %".55" = load i64, i64* %"esc_run"
  %".56" = getelementptr i8, i8* %".2", i64 %".55"
  %".57" = sub i64 %".11", %".55"
  %".58" = call i8* @"rawstr_append"(i8* %".1", i8* %".56", i64 %".57")
  br label %"esc_hex"
esc_hex:
  %".60" = lshr i8 %".15", 4
  %".61" = and i8 %".15", 15
  %".62" = getelementptr i8, i8* %".7", i32 0
  store i8 92, i8* %".62"
  %".64" = getelementptr i8, i8* %".7", i32 1
  store i8 120, i8* %".64"
  %".66" = zext i8 %".60" to i32
  %".67" = getelementptr i8, i8* %".6", i32 %".66"
  %".68" = load i8, i8* %".67"
  %".69" = getelementptr i8, i8* %".7", i32 2
  store i8 %".68", i8* %".69"
  %".71" = zext i8 %".61" to i32
  %".72" = getelementptr i8, i8* %".6", i32 %".71"
  %".73" = load i8, i8* %".72"
  %".74" = getelementptr i8, i8* %".7", i32 3
  store i8 %".73", i8* %".74"
  %".76" = call i8* @"rawstr_append"(i8* %".1", i8* %".7", i64 4)
  %".77" = add i64 %".11", 1
  store i64 %".77", i64* %"esc_run"
  br label %"esc_adv"
esc_plain:
  br label %"esc_adv"
esc_adv:
  %".81" = add i64 %".11", 1
  store i64 %".81", i64* %"esc_i"
  br label %"esc_cond"
esc_done:
  %".84" = load i64, i64* %"esc_run"
  %".85" = icmp slt i64 %".84", %".3"
  br i1 %".85", label %"esc_flush_tail", label %"esc_leave"
esc_flush_tail:
  %".87" = load i64, i64* %"esc_run"
  %".88" = getelementptr i8, i8* %".2", i64 %".87"
  %".89" = sub i64 %".3", %".87"
  %".90" = call i8* @"rawstr_append"(i8* %".1", i8* %".88", i64 %".89")
  br label %"esc_leave"
esc_leave:
  ret void
}

define void @"pyobj_repr_append"(i8* %".1", {i32, i8*}* %".2")
{
ra_entry:
  %".4" = icmp eq {i32, i8*}* %".2", null
  br i1 %".4", label %"ra_null", label %"ra_dispatch"
ra_null:
  %".6" = getelementptr [5 x i8], [5 x i8]* @"str.None", i32 0, i32 0
  %".7" = call i8* @"rawstr_append"(i8* %".1", i8* %".6", i64 4)
  ret void
ra_dispatch:
  %".9" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 0
  %".10" = load i32, i32* %".9"
  switch i32 %".10", label %"ra_fall" [i32 0, label %"ra_scalar" i32 1, label %"ra_scalar" i32 3, label %"ra_scalar" i32 2, label %"ra_str" i32 4, label %"ra_list" i32 9, label %"ra_tuple" i32 5, label %"ra_dict" i32 8, label %"ra_set"]
ra_scalar:
  %".12" = call {i32, i8*}* @"pyobj_str_conv"({i32, i8*}* %".2")
  %".13" = getelementptr {i32, i8*}, {i32, i8*}* %".12", i32 0, i32 1
  %".14" = load i8*, i8** %".13"
  %".15" = bitcast i8* %".14" to {i32, i8*}*
  %".16" = getelementptr {i32, i8*}, {i32, i8*}* %".15", i32 0, i32 0
  %".17" = load i32, i32* %".16"
  %".18" = getelementptr {i32, i8*}, {i32, i8*}* %".15", i32 0, i32 1
  %".19" = load i8*, i8** %".18"
  %".20" = zext i32 %".17" to i64
  %".21" = call i8* @"rawstr_append"(i8* %".1", i8* %".19", i64 %".20")
  ret void
ra_str:
  %".23" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 1
  %".24" = load i8*, i8** %".23"
  %".25" = bitcast i8* %".24" to {i32, i8*}*
  %".26" = getelementptr {i32, i8*}, {i32, i8*}* %".25", i32 0, i32 0
  %".27" = load i32, i32* %".26"
  %".28" = zext i32 %".27" to i64
  %".29" = getelementptr {i32, i8*}, {i32, i8*}* %".25", i32 0, i32 1
  %".30" = load i8*, i8** %".29"
  %".31" = call i1 @"pyobj_repr_dquote"(i8* %".30", i64 %".28")
  %".32" = select  i1 %".31", i8 34, i8 39
  %"ra_open" = alloca i8
  store i8 %".32", i8* %"ra_open"
  %".34" = call i8* @"rawstr_append"(i8* %".1", i8* %"ra_open", i64 1)
  call void @"rawstr_repr_escape"(i8* %".1", i8* %".30", i64 %".28", i1 %".31")
  store i8 %".32", i8* %"ra_open"
  %".37" = call i8* @"rawstr_append"(i8* %".1", i8* %"ra_open", i64 1)
  ret void
ra_list:
  %".39" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 1
  %".40" = load i8*, i8** %".39"
  %".41" = bitcast i8* %".40" to {i64, i64, {i32, i8*}**}*
  %".42" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".41", i32 0, i32 0
  %".43" = load i64, i64* %".42"
  %".44" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".41", i32 0, i32 2
  %".45" = load {i32, i8*}**, {i32, i8*}*** %".44"
  %".46" = getelementptr [2 x i8], [2 x i8]* @"str._5b", i32 0, i32 0
  %".47" = call i8* @"rawstr_append"(i8* %".1", i8* %".46", i64 1)
  %"ra_li" = alloca i64
  store i64 0, i64* %"ra_li"
  br label %"ra_lcond"
ra_tuple:
  %".67" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 1
  %".68" = load i8*, i8** %".67"
  %".69" = bitcast i8* %".68" to {i64, i64, {i32, i8*}**}*
  %".70" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".69", i32 0, i32 0
  %".71" = load i64, i64* %".70"
  %".72" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".69", i32 0, i32 2
  %".73" = load {i32, i8*}**, {i32, i8*}*** %".72"
  %".74" = getelementptr [2 x i8], [2 x i8]* @"str._28", i32 0, i32 0
  %".75" = call i8* @"rawstr_append"(i8* %".1", i8* %".74", i64 1)
  %"ra_ti" = alloca i64
  store i64 0, i64* %"ra_ti"
  br label %"ra_tcond"
ra_dict:
  %".102" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 1
  %".103" = load i8*, i8** %".102"
  %".104" = bitcast i8* %".103" to {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}*
  %".105" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".104", i32 0, i32 0
  %".106" = load i64, i64* %".105"
  %".107" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".104", i32 0, i32 1
  %".108" = load i64, i64* %".107"
  %".109" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".104", i32 0, i32 2
  %".110" = load i64, i64* %".109"
  %".111" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".104", i32 0, i32 3
  %".112" = load i64*, i64** %".111"
  %".113" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".104", i32 0, i32 4
  %".114" = load [0 x {{i32, i8*}*, {i32, i8*}*}]*, [0 x {{i32, i8*}*, {i32, i8*}*}]** %".113"
  %".115" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".104", i32 0, i32 1
  %".116" = load i64, i64* %".115"
  %".117" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".104", i32 0, i32 4
  %".118" = load [0 x {{i32, i8*}*, {i32, i8*}*}]*, [0 x {{i32, i8*}*, {i32, i8*}*}]** %".117"
  %".119" = getelementptr [2 x i8], [2 x i8]* @"str._7b", i32 0, i32 0
  %".120" = call i8* @"rawstr_append"(i8* %".1", i8* %".119", i64 1)
  %"ra_di" = alloca i64
  %"ra_dn" = alloca i64
  store i64 0, i64* %"ra_di"
  store i64 0, i64* %"ra_dn"
  br label %"ra_dcond"
ra_set:
  %".154" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 1
  %".155" = load i8*, i8** %".154"
  %".156" = bitcast i8* %".155" to {i64, i64, {i32, i8*}**}*
  %".157" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".156", i32 0, i32 0
  %".158" = load i64, i64* %".157"
  %".159" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".156", i32 0, i32 2
  %".160" = load {i32, i8*}**, {i32, i8*}*** %".159"
  %".161" = icmp eq i64 %".158", 0
  br i1 %".161", label %"ra_sempty", label %"ra_snonempty"
ra_fall:
  %".187" = call {i32, i8*}* @"pyobj_str_conv"({i32, i8*}* %".2")
  %".188" = getelementptr {i32, i8*}, {i32, i8*}* %".187", i32 0, i32 1
  %".189" = load i8*, i8** %".188"
  %".190" = bitcast i8* %".189" to {i32, i8*}*
  %".191" = getelementptr {i32, i8*}, {i32, i8*}* %".190", i32 0, i32 0
  %".192" = load i32, i32* %".191"
  %".193" = getelementptr {i32, i8*}, {i32, i8*}* %".190", i32 0, i32 1
  %".194" = load i8*, i8** %".193"
  %".195" = zext i32 %".192" to i64
  %".196" = call i8* @"rawstr_append"(i8* %".1", i8* %".194", i64 %".195")
  ret void
ra_lcond:
  %".50" = load i64, i64* %"ra_li"
  %".51" = icmp slt i64 %".50", %".43"
  br i1 %".51", label %"ra_lbody", label %"ra_ldone"
ra_lbody:
  %".53" = icmp eq i64 %".50", 0
  br i1 %".53", label %"ra_lelem", label %"ra_lsep"
ra_lsep:
  %".55" = getelementptr [3 x i8], [3 x i8]* @"str._2c_20", i32 0, i32 0
  %".56" = call i8* @"rawstr_append"(i8* %".1", i8* %".55", i64 2)
  br label %"ra_lelem"
ra_lelem:
  %".58" = getelementptr {i32, i8*}*, {i32, i8*}** %".45", i64 %".50"
  %".59" = load {i32, i8*}*, {i32, i8*}** %".58"
  call void @"pyobj_repr_append"(i8* %".1", {i32, i8*}* %".59")
  %".61" = add i64 %".50", 1
  store i64 %".61", i64* %"ra_li"
  br label %"ra_lcond"
ra_ldone:
  %".64" = getelementptr [2 x i8], [2 x i8]* @"str._5d", i32 0, i32 0
  %".65" = call i8* @"rawstr_append"(i8* %".1", i8* %".64", i64 1)
  ret void
ra_tcond:
  %".78" = load i64, i64* %"ra_ti"
  %".79" = icmp slt i64 %".78", %".71"
  br i1 %".79", label %"ra_tbody", label %"ra_tdone"
ra_tbody:
  %".81" = icmp eq i64 %".78", 0
  br i1 %".81", label %"ra_telem", label %"ra_tsep"
ra_tsep:
  %".83" = getelementptr [3 x i8], [3 x i8]* @"str._2c_20", i32 0, i32 0
  %".84" = call i8* @"rawstr_append"(i8* %".1", i8* %".83", i64 2)
  br label %"ra_telem"
ra_telem:
  %".86" = getelementptr {i32, i8*}*, {i32, i8*}** %".73", i64 %".78"
  %".87" = load {i32, i8*}*, {i32, i8*}** %".86"
  call void @"pyobj_repr_append"(i8* %".1", {i32, i8*}* %".87")
  %".89" = add i64 %".78", 1
  store i64 %".89", i64* %"ra_ti"
  br label %"ra_tcond"
ra_tdone:
  %".92" = icmp eq i64 %".71", 1
  br i1 %".92", label %"ra_tone", label %"ra_tout"
ra_tone:
  %".94" = getelementptr [2 x i8], [2 x i8]* @"str._2c", i32 0, i32 0
  %".95" = call i8* @"rawstr_append"(i8* %".1", i8* %".94", i64 1)
  %".96" = getelementptr [2 x i8], [2 x i8]* @"str._29", i32 0, i32 0
  %".97" = call i8* @"rawstr_append"(i8* %".1", i8* %".96", i64 1)
  ret void
ra_tout:
  %".99" = getelementptr [2 x i8], [2 x i8]* @"str._29", i32 0, i32 0
  %".100" = call i8* @"rawstr_append"(i8* %".1", i8* %".99", i64 1)
  ret void
ra_dcond:
  %".124" = load i64, i64* %"ra_di"
  %".125" = icmp slt i64 %".124", %".116"
  br i1 %".125", label %"ra_dbody", label %"ra_ddone"
ra_dbody:
  %".127" = getelementptr [0 x {{i32, i8*}*, {i32, i8*}*}], [0 x {{i32, i8*}*, {i32, i8*}*}]* %".118", i32 0, i64 %".124"
  %".128" = getelementptr {{i32, i8*}*, {i32, i8*}*}, {{i32, i8*}*, {i32, i8*}*}* %".127", i32 0, i32 0
  %".129" = load {i32, i8*}*, {i32, i8*}** %".128"
  %".130" = icmp ne {i32, i8*}* %".129", null
  br i1 %".130", label %"ra_dlive", label %"ra_dskip"
ra_dlive:
  %".132" = load i64, i64* %"ra_dn"
  %".133" = icmp eq i64 %".132", 0
  br i1 %".133", label %"ra_dkv", label %"ra_dsep"
ra_dskip:
  %".147" = load i64, i64* %"ra_di"
  %".148" = add i64 %".147", 1
  store i64 %".148", i64* %"ra_di"
  br label %"ra_dcond"
ra_dsep:
  %".135" = getelementptr [3 x i8], [3 x i8]* @"str._2c_20", i32 0, i32 0
  %".136" = call i8* @"rawstr_append"(i8* %".1", i8* %".135", i64 2)
  br label %"ra_dkv"
ra_dkv:
  call void @"pyobj_repr_append"(i8* %".1", {i32, i8*}* %".129")
  %".139" = getelementptr [3 x i8], [3 x i8]* @"str._3a_20", i32 0, i32 0
  %".140" = call i8* @"rawstr_append"(i8* %".1", i8* %".139", i64 2)
  %".141" = getelementptr {{i32, i8*}*, {i32, i8*}*}, {{i32, i8*}*, {i32, i8*}*}* %".127", i32 0, i32 1
  %".142" = load {i32, i8*}*, {i32, i8*}** %".141"
  call void @"pyobj_repr_append"(i8* %".1", {i32, i8*}* %".142")
  %".144" = add i64 %".132", 1
  store i64 %".144", i64* %"ra_dn"
  br label %"ra_dskip"
ra_ddone:
  %".151" = getelementptr [2 x i8], [2 x i8]* @"str._7d", i32 0, i32 0
  %".152" = call i8* @"rawstr_append"(i8* %".1", i8* %".151", i64 1)
  ret void
ra_sempty:
  %".163" = getelementptr [6 x i8], [6 x i8]* @"str.set_28_29", i32 0, i32 0
  %".164" = call i8* @"rawstr_append"(i8* %".1", i8* %".163", i64 5)
  ret void
ra_snonempty:
  %".166" = getelementptr [2 x i8], [2 x i8]* @"str._7b", i32 0, i32 0
  %".167" = call i8* @"rawstr_append"(i8* %".1", i8* %".166", i64 1)
  %"ra_si" = alloca i64
  store i64 0, i64* %"ra_si"
  br label %"ra_scond"
ra_scond:
  %".170" = load i64, i64* %"ra_si"
  %".171" = icmp slt i64 %".170", %".158"
  br i1 %".171", label %"ra_sbody", label %"ra_sdone"
ra_sbody:
  %".173" = icmp eq i64 %".170", 0
  br i1 %".173", label %"ra_selem", label %"ra_ssep"
ra_ssep:
  %".175" = getelementptr [3 x i8], [3 x i8]* @"str._2c_20", i32 0, i32 0
  %".176" = call i8* @"rawstr_append"(i8* %".1", i8* %".175", i64 2)
  br label %"ra_selem"
ra_selem:
  %".178" = getelementptr {i32, i8*}*, {i32, i8*}** %".160", i64 %".170"
  %".179" = load {i32, i8*}*, {i32, i8*}** %".178"
  call void @"pyobj_repr_append"(i8* %".1", {i32, i8*}* %".179")
  %".181" = add i64 %".170", 1
  store i64 %".181", i64* %"ra_si"
  br label %"ra_scond"
ra_sdone:
  %".184" = getelementptr [2 x i8], [2 x i8]* @"str._7d", i32 0, i32 0
  %".185" = call i8* @"rawstr_append"(i8* %".1", i8* %".184", i64 1)
  ret void
}

@"str._2c" = constant [2 x i8] c",\00"
define i64 @"rawstr_count"(i8* %".1", i8* %".2", i64 %".3")
{
entry:
  %".5" = bitcast i8* %".1" to {i64, i64, i8*, i64}*
  %".6" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".5", i32 0, i32 2
  %".7" = load i8*, i8** %".6"
  %".8" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".5", i32 0, i32 0
  %".9" = load i64, i64* %".8"
  %".10" = icmp eq i64 %".3", 0
  br i1 %".10", label %"rc_empty", label %"rc_init"
rc_empty:
  %".12" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".5", i32 0, i32 3
  %".13" = load i64, i64* %".12"
  %".14" = add i64 %".13", 1
  ret i64 %".14"
rc_init:
  %"rc_count" = alloca i64
  %"rc_pos" = alloca i64
  %"rc_j" = alloca i64
  store i64 0, i64* %"rc_count"
  store i64 0, i64* %"rc_pos"
  br label %"rc_cond"
rc_cond:
  %".19" = load i64, i64* %"rc_pos"
  %".20" = sub i64 %".9", %".3"
  %".21" = add i64 %".20", 1
  %".22" = icmp slt i64 %".19", %".21"
  br i1 %".22", label %"rc_body", label %"rc_end"
rc_body:
  store i64 0, i64* %"rc_j"
  br label %"rc_cmp"
rc_cmp:
  %".26" = load i64, i64* %"rc_j"
  %".27" = icmp slt i64 %".26", %".3"
  br i1 %".27", label %"rc_byte", label %"rc_hit"
rc_byte:
  %".29" = load i64, i64* %"rc_pos"
  %".30" = add i64 %".29", %".26"
  %".31" = getelementptr i8, i8* %".7", i64 %".30"
  %".32" = load i8, i8* %".31"
  %".33" = getelementptr i8, i8* %".2", i64 %".26"
  %".34" = load i8, i8* %".33"
  %".35" = icmp eq i8 %".32", %".34"
  br i1 %".35", label %"rc_next", label %"rc_miss"
rc_next:
  %".37" = add i64 %".26", 1
  store i64 %".37", i64* %"rc_j"
  br label %"rc_cmp"
rc_miss:
  %".40" = load i64, i64* %"rc_pos"
  %".41" = add i64 %".40", 1
  store i64 %".41", i64* %"rc_pos"
  br label %"rc_cond"
rc_hit:
  %".44" = load i64, i64* %"rc_count"
  %".45" = add i64 %".44", 1
  store i64 %".45", i64* %"rc_count"
  %".47" = load i64, i64* %"rc_pos"
  %".48" = add i64 %".47", %".3"
  store i64 %".48", i64* %"rc_pos"
  br label %"rc_cond"
rc_end:
  %".51" = load i64, i64* %"rc_count"
  ret i64 %".51"
}

define void @"rawlist_str_set"(i8* %".1", i64 %".2", i8* %".3")
{
entry:
  %".5" = bitcast i8* %".1" to {i64, i64, i8*}*
  %".6" = getelementptr {i64, i64, i8*}, {i64, i64, i8*}* %".5", i32 0, i32 0
  %".7" = load i64, i64* %".6"
  %".8" = icmp slt i64 %".2", 0
  br i1 %".8", label %"negative", label %"bounds"
negative:
  %".10" = add i64 %".2", %".7"
  br label %"bounds"
bounds:
  %".12" = phi  i64 [%".2", %"entry"], [%".10", %"negative"]
  %".13" = icmp sge i64 %".12", 0
  %".14" = icmp slt i64 %".12", %".7"
  %".15" = and i1 %".13", %".14"
  br i1 %".15", label %"ok", label %"index_error"
ok:
  %".20" = getelementptr {i64, i64, i8*}, {i64, i64, i8*}* %".5", i32 0, i32 2
  %".21" = load i8*, i8** %".20"
  %".22" = bitcast i8* %".21" to i64*
  %".23" = getelementptr i64, i64* %".22", i64 %".12"
  %".24" = load i64, i64* %".23"
  %".25" = icmp eq i64 %".24", 0
  br i1 %".25", label %"set_dead", label %"set_live"
index_error:
  %".17" = getelementptr [47 x i8], [47 x i8]* @"str.IndexError_3a_20list_20assignment_20index_20out_20of_20range", i32 0, i32 0
  call void @"silu_panic"(i8* %".17")
  unreachable
set_dead:
  br label %"set_store"
set_live:
  %".28" = inttoptr i64 %".24" to i8*
  call void @"rawstr_free"(i8* %".28")
  br label %"set_store"
set_store:
  %".31" = call i8* @"rawstr_copy"(i8* %".3")
  %".32" = ptrtoint i8* %".31" to i64
  store i64 %".32", i64* %".23"
  ret void
}

define i8* @"rawlist_str_get"(i8* %".1", i64 %".2")
{
entry:
  %".4" = bitcast i8* %".1" to {i64, i64, i8*}*
  %".5" = getelementptr {i64, i64, i8*}, {i64, i64, i8*}* %".4", i32 0, i32 0
  %".6" = load i64, i64* %".5"
  %".7" = icmp slt i64 %".2", 0
  br i1 %".7", label %"negative", label %"bounds"
negative:
  %".9" = add i64 %".2", %".6"
  br label %"bounds"
bounds:
  %".11" = phi  i64 [%".2", %"entry"], [%".9", %"negative"]
  %".12" = icmp sge i64 %".11", 0
  %".13" = icmp slt i64 %".11", %".6"
  %".14" = and i1 %".12", %".13"
  br i1 %".14", label %"ok", label %"index_error"
ok:
  %".19" = getelementptr {i64, i64, i8*}, {i64, i64, i8*}* %".4", i32 0, i32 2
  %".20" = load i8*, i8** %".19"
  %".21" = bitcast i8* %".20" to i64*
  %".22" = getelementptr i64, i64* %".21", i64 %".11"
  %".23" = load i64, i64* %".22"
  %".24" = inttoptr i64 %".23" to i8*
  %".25" = call i8* @"rawstr_copy"(i8* %".24")
  ret i8* %".25"
index_error:
  %".16" = getelementptr [36 x i8], [36 x i8]* @"str.IndexError_3a_20list_20index_20out_20of_20range", i32 0, i32 0
  call void @"silu_panic"(i8* %".16")
  unreachable
}

define i8* @"rawlist_str_copy_into"(i8* %".1", i64 %".2", i8* %".3")
{
entry:
  %".5" = bitcast i8* %".1" to {i64, i64, i8*}*
  %".6" = getelementptr {i64, i64, i8*}, {i64, i64, i8*}* %".5", i32 0, i32 0
  %".7" = load i64, i64* %".6"
  %".8" = icmp slt i64 %".2", 0
  br i1 %".8", label %"negative", label %"bounds"
negative:
  %".10" = add i64 %".2", %".7"
  br label %"bounds"
bounds:
  %".12" = phi  i64 [%".2", %"entry"], [%".10", %"negative"]
  %".13" = icmp sge i64 %".12", 0
  %".14" = icmp slt i64 %".12", %".7"
  %".15" = and i1 %".13", %".14"
  br i1 %".15", label %"ok", label %"index_error"
ok:
  %".20" = getelementptr {i64, i64, i8*}, {i64, i64, i8*}* %".5", i32 0, i32 2
  %".21" = load i8*, i8** %".20"
  %".22" = bitcast i8* %".21" to i64*
  %".23" = getelementptr i64, i64* %".22", i64 %".12"
  %".24" = load i64, i64* %".23"
  %".25" = inttoptr i64 %".24" to i8*
  %".26" = bitcast i8* %".25" to {i64, i64, i8*, i64}*
  %".27" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".26", i32 0, i32 0
  %".28" = load i64, i64* %".27"
  %".29" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".26", i32 0, i32 3
  %".30" = load i64, i64* %".29"
  %".31" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".26", i32 0, i32 2
  %".32" = load i8*, i8** %".31"
  %".33" = ptrtoint i8* %".3" to i64
  %".34" = icmp eq i64 %".33", 0
  br i1 %".34", label %"fresh", label %"owned"
index_error:
  %".17" = getelementptr [36 x i8], [36 x i8]* @"str.IndexError_3a_20list_20index_20out_20of_20range", i32 0, i32 0
  call void @"silu_panic"(i8* %".17")
  unreachable
fresh:
  %".41" = call i8* @"malloc"(i64 %".28")
  call void @"llvm.memcpy.p0i8.p0i8.i64"(i8* %".41", i8* %".32", i64 %".28", i1 0)
  %".43" = call i8* @"malloc"(i64 32)
  %".44" = bitcast i8* %".43" to {i64, i64, i8*, i64}*
  %".45" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".44", i32 0, i32 0
  store i64 %".28", i64* %".45"
  %".47" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".44", i32 0, i32 1
  store i64 %".28", i64* %".47"
  %".49" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".44", i32 0, i32 2
  store i8* %".41", i8** %".49"
  %".51" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".44", i32 0, i32 3
  store i64 %".30", i64* %".51"
  %".53" = bitcast {i64, i64, i8*, i64}* %".44" to i8*
  ret i8* %".53"
owned:
  %".36" = bitcast i8* %".3" to {i64, i64, i8*, i64}*
  %".37" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".36", i32 0, i32 1
  %".38" = load i64, i64* %".37"
  %".39" = icmp slt i64 %".38", 0
  br i1 %".39", label %"fresh", label %"fit"
fit:
  call void @"cpoff_purge"(i8* %".3")
  %".56" = bitcast i8* %".3" to {i64, i64, i8*, i64}*
  %".57" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".56", i32 0, i32 1
  %".58" = load i64, i64* %".57"
  %".59" = icmp sge i64 %".58", %".28"
  br i1 %".59", label %"copy", label %"grow"
grow:
  %".61" = mul i64 %".58", 2
  %".62" = icmp sge i64 %".61", %".28"
  %".63" = select  i1 %".62", i64 %".61", i64 %".28"
  %".64" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".56", i32 0, i32 2
  %".65" = load i8*, i8** %".64"
  %".66" = call i8* @"realloc"(i8* %".65", i64 %".63")
  %".67" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".56", i32 0, i32 2
  store i8* %".66", i8** %".67"
  %".69" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".56", i32 0, i32 1
  store i64 %".63", i64* %".69"
  br label %"copy"
copy:
  %".72" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".56", i32 0, i32 2
  %".73" = load i8*, i8** %".72"
  call void @"llvm.memcpy.p0i8.p0i8.i64"(i8* %".73", i8* %".32", i64 %".28", i1 0)
  %".75" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".56", i32 0, i32 0
  store i64 %".28", i64* %".75"
  %".77" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".56", i32 0, i32 3
  store i64 %".30", i64* %".77"
  ret i8* %".3"
}

define i8* @"rawlist_str_ptr"(i8* %".1", i64 %".2")
{
entry:
  %".4" = bitcast i8* %".1" to {i64, i64, i8*}*
  %".5" = getelementptr {i64, i64, i8*}, {i64, i64, i8*}* %".4", i32 0, i32 2
  %".6" = load i8*, i8** %".5"
  %".7" = bitcast i8* %".6" to i64*
  %".8" = getelementptr i64, i64* %".7", i64 %".2"
  %".9" = load i64, i64* %".8"
  %".10" = inttoptr i64 %".9" to i8*
  ret i8* %".10"
}

define i1 @"rawlist_str_contains"(i8* %".1", i8* %".2")
{
entry:
  %".4" = bitcast i8* %".1" to {i64, i64, i8*}*
  %".5" = getelementptr {i64, i64, i8*}, {i64, i64, i8*}* %".4", i32 0, i32 0
  %".6" = load i64, i64* %".5"
  %".7" = getelementptr {i64, i64, i8*}, {i64, i64, i8*}* %".4", i32 0, i32 2
  %".8" = load i8*, i8** %".7"
  %"rlsc_i" = alloca i64
  store i64 0, i64* %"rlsc_i"
  br label %"scan_cond"
scan_cond:
  %".11" = load i64, i64* %"rlsc_i"
  %".12" = icmp slt i64 %".11", %".6"
  br i1 %".12", label %"scan_body", label %"miss"
scan_body:
  %".14" = bitcast i8* %".8" to i64*
  %".15" = getelementptr i64, i64* %".14", i64 %".11"
  %".16" = load i64, i64* %".15"
  %".17" = inttoptr i64 %".16" to i8*
  %".18" = call i1 @"rawstr_eq"(i8* %".17", i8* %".2")
  br i1 %".18", label %"found", label %"scan_step"
scan_step:
  %".20" = add i64 %".11", 1
  store i64 %".20", i64* %"rlsc_i"
  br label %"scan_cond"
found:
  ret i1 1
miss:
  ret i1 0
}

define void @"rawlist_str_clear"(i8* %".1")
{
entry:
  %".3" = bitcast i8* %".1" to {i64, i64, i8*}*
  %".4" = getelementptr {i64, i64, i8*}, {i64, i64, i8*}* %".3", i32 0, i32 0
  %".5" = load i64, i64* %".4"
  %".6" = getelementptr {i64, i64, i8*}, {i64, i64, i8*}* %".3", i32 0, i32 2
  %".7" = load i8*, i8** %".6"
  %"rlcl_i" = alloca i64
  store i64 0, i64* %"rlcl_i"
  br label %"clear_cond"
clear_cond:
  %".10" = load i64, i64* %"rlcl_i"
  %".11" = icmp slt i64 %".10", %".5"
  br i1 %".11", label %"clear_body", label %"clear_done"
clear_body:
  %".13" = bitcast i8* %".7" to i64*
  %".14" = getelementptr i64, i64* %".13", i64 %".10"
  %".15" = load i64, i64* %".14"
  %".16" = icmp eq i64 %".15", 0
  br i1 %".16", label %"cl_dead", label %"cl_live"
clear_skip:
  %".24" = add i64 %".10", 1
  store i64 %".24", i64* %"rlcl_i"
  br label %"clear_cond"
clear_done:
  %".27" = getelementptr {i64, i64, i8*}, {i64, i64, i8*}* %".3", i32 0, i32 0
  store i64 0, i64* %".27"
  ret void
cl_dead:
  br label %"clear_skip"
cl_live:
  %".19" = inttoptr i64 %".15" to i8*
  call void @"rawstr_free"(i8* %".19")
  %".21" = getelementptr i64, i64* %".13", i64 %".10"
  store i64 0, i64* %".21"
  br label %"clear_skip"
}

define i1 @"rawlist_contains_bits"(i8* %".1", i64 %".2")
{
entry:
  %".4" = bitcast i8* %".1" to {i64, i64, i8*}*
  %".5" = getelementptr {i64, i64, i8*}, {i64, i64, i8*}* %".4", i32 0, i32 0
  %".6" = load i64, i64* %".5"
  %".7" = getelementptr {i64, i64, i8*}, {i64, i64, i8*}* %".4", i32 0, i32 2
  %".8" = load i8*, i8** %".7"
  %".9" = bitcast i8* %".8" to i64*
  %"rlc_i" = alloca i64
  store i64 0, i64* %"rlc_i"
  br label %"scan_cond"
scan_cond:
  %".12" = load i64, i64* %"rlc_i"
  %".13" = icmp slt i64 %".12", %".6"
  br i1 %".13", label %"scan_body", label %"miss"
scan_body:
  %".15" = getelementptr i64, i64* %".9", i64 %".12"
  %".16" = load i64, i64* %".15"
  %".17" = icmp eq i64 %".16", %".2"
  br i1 %".17", label %"found", label %"scan_step"
scan_step:
  %".19" = add i64 %".12", 1
  store i64 %".19", i64* %"rlc_i"
  br label %"scan_cond"
found:
  ret i1 1
miss:
  ret i1 0
}

define i64 @"rawlist_count_bits"(i8* %".1", i64 %".2")
{
entry:
  %".4" = bitcast i8* %".1" to {i64, i64, i8*}*
  %".5" = getelementptr {i64, i64, i8*}, {i64, i64, i8*}* %".4", i32 0, i32 0
  %".6" = load i64, i64* %".5"
  %".7" = getelementptr {i64, i64, i8*}, {i64, i64, i8*}* %".4", i32 0, i32 2
  %".8" = load i8*, i8** %".7"
  %"rlsc_i" = alloca i64
  %"rlsc_n" = alloca i64
  store i64 0, i64* %"rlsc_i"
  store i64 0, i64* %"rlsc_n"
  br label %"scan_cond"
scan_cond:
  %".12" = load i64, i64* %"rlsc_i"
  %".13" = icmp slt i64 %".12", %".6"
  br i1 %".13", label %"scan_body", label %"miss"
scan_body:
  %".15" = bitcast i8* %".8" to i64*
  %".16" = getelementptr i64, i64* %".15", i64 %".12"
  %".17" = load i64, i64* %".16"
  %".18" = icmp eq i64 %".17", %".2"
  br i1 %".18", label %"hit_step", label %"scan_step"
hit_step:
  %".20" = load i64, i64* %"rlsc_n"
  %".21" = add i64 %".20", 1
  store i64 %".21", i64* %"rlsc_n"
  br label %"scan_step"
scan_step:
  %".24" = add i64 %".12", 1
  store i64 %".24", i64* %"rlsc_i"
  br label %"scan_cond"
miss:
  %".27" = load i64, i64* %"rlsc_n"
  ret i64 %".27"
}

define i64 @"rawlist_index_bits"(i8* %".1", i64 %".2")
{
entry:
  %".4" = bitcast i8* %".1" to {i64, i64, i8*}*
  %".5" = getelementptr {i64, i64, i8*}, {i64, i64, i8*}* %".4", i32 0, i32 0
  %".6" = load i64, i64* %".5"
  %".7" = getelementptr {i64, i64, i8*}, {i64, i64, i8*}* %".4", i32 0, i32 2
  %".8" = load i8*, i8** %".7"
  %"rlsi_i" = alloca i64
  store i64 0, i64* %"rlsi_i"
  br label %"scan_cond"
scan_cond:
  %".11" = load i64, i64* %"rlsi_i"
  %".12" = icmp slt i64 %".11", %".6"
  br i1 %".12", label %"scan_body", label %"miss"
scan_body:
  %".14" = bitcast i8* %".8" to i64*
  %".15" = getelementptr i64, i64* %".14", i64 %".11"
  %".16" = load i64, i64* %".15"
  %".17" = icmp eq i64 %".16", %".2"
  br i1 %".17", label %"found", label %"scan_step"
found:
  ret i64 %".11"
scan_step:
  %".19" = add i64 %".11", 1
  store i64 %".19", i64* %"rlsi_i"
  br label %"scan_cond"
miss:
  ret i64 -1
}

define i64 @"rawlist_str_count"(i8* %".1", i8* %".2")
{
entry:
  %".4" = bitcast i8* %".1" to {i64, i64, i8*}*
  %".5" = getelementptr {i64, i64, i8*}, {i64, i64, i8*}* %".4", i32 0, i32 0
  %".6" = load i64, i64* %".5"
  %".7" = getelementptr {i64, i64, i8*}, {i64, i64, i8*}* %".4", i32 0, i32 2
  %".8" = load i8*, i8** %".7"
  %"rlsc_i" = alloca i64
  %"rlsc_n" = alloca i64
  store i64 0, i64* %"rlsc_i"
  store i64 0, i64* %"rlsc_n"
  br label %"scan_cond"
scan_cond:
  %".12" = load i64, i64* %"rlsc_i"
  %".13" = icmp slt i64 %".12", %".6"
  br i1 %".13", label %"scan_body", label %"miss"
scan_body:
  %".15" = bitcast i8* %".8" to i64*
  %".16" = getelementptr i64, i64* %".15", i64 %".12"
  %".17" = load i64, i64* %".16"
  %".18" = inttoptr i64 %".17" to i8*
  %".19" = call i1 @"rawstr_eq"(i8* %".18", i8* %".2")
  br i1 %".19", label %"hit_step", label %"scan_step"
hit_step:
  %".21" = load i64, i64* %"rlsc_n"
  %".22" = add i64 %".21", 1
  store i64 %".22", i64* %"rlsc_n"
  br label %"scan_step"
scan_step:
  %".25" = add i64 %".12", 1
  store i64 %".25", i64* %"rlsc_i"
  br label %"scan_cond"
miss:
  %".28" = load i64, i64* %"rlsc_n"
  ret i64 %".28"
}

define i64 @"rawlist_str_index"(i8* %".1", i8* %".2")
{
entry:
  %".4" = bitcast i8* %".1" to {i64, i64, i8*}*
  %".5" = getelementptr {i64, i64, i8*}, {i64, i64, i8*}* %".4", i32 0, i32 0
  %".6" = load i64, i64* %".5"
  %".7" = getelementptr {i64, i64, i8*}, {i64, i64, i8*}* %".4", i32 0, i32 2
  %".8" = load i8*, i8** %".7"
  %"rlsi_i" = alloca i64
  store i64 0, i64* %"rlsi_i"
  br label %"scan_cond"
scan_cond:
  %".11" = load i64, i64* %"rlsi_i"
  %".12" = icmp slt i64 %".11", %".6"
  br i1 %".12", label %"scan_body", label %"miss"
scan_body:
  %".14" = bitcast i8* %".8" to i64*
  %".15" = getelementptr i64, i64* %".14", i64 %".11"
  %".16" = load i64, i64* %".15"
  %".17" = inttoptr i64 %".16" to i8*
  %".18" = call i1 @"rawstr_eq"(i8* %".17", i8* %".2")
  br i1 %".18", label %"found", label %"scan_step"
found:
  ret i64 %".11"
scan_step:
  %".20" = add i64 %".11", 1
  store i64 %".20", i64* %"rlsi_i"
  br label %"scan_cond"
miss:
  ret i64 -1
}

define {i32, i8*}* @"rawstr_to_pystr"(i8* %".1")
{
entry:
  %".3" = icmp eq i8* %".1", null
  br i1 %".3", label %"is_none", label %"ok"
is_none:
  ret {i32, i8*}* null
ok:
  %".6" = bitcast i8* %".1" to {i64, i64, i8*, i64}*
  %".7" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".6", i32 0, i32 0
  %".8" = load i64, i64* %".7"
  %".9" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".6", i32 0, i32 2
  %".10" = load i8*, i8** %".9"
  %".11" = call i8* @"malloc"(i64 %".8")
  call void @"llvm.memcpy.p0i8.p0i8.i64"(i8* %".11", i8* %".10", i64 %".8", i1 0)
  %".13" = trunc i64 %".8" to i32
  %".14" = call {i32, i8*}* @"create_str"(i8* %".11", i32 %".13")
  ret {i32, i8*}* %".14"
}

define i8* @"pystr_to_rawstr"({i32, i8*}* %".1")
{
entry:
  %".3" = icmp eq {i32, i8*}* %".1", null
  br i1 %".3", label %"none_error", label %"ok"
ok:
  %".5" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 0
  %".6" = load i32, i32* %".5"
  %".7" = icmp eq i32 %".6", 2
  br i1 %".7", label %"str_ok", label %"type_error"
none_error:
  %".32" = getelementptr [38 x i8], [38 x i8]* @"str.TypeError_3a_20None_20cannot_20be_20used_20as_20str", i32 0, i32 0
  call void @"silu_panic"(i8* %".32")
  unreachable
type_error:
  %".35" = getelementptr [24 x i8], [24 x i8]* @"str.TypeError_3a_20expected_20str", i32 0, i32 0
  call void @"silu_panic"(i8* %".35")
  unreachable
str_ok:
  %".9" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".10" = load i8*, i8** %".9"
  %".11" = bitcast i8* %".10" to {i32, i8*}*
  %".12" = getelementptr {i32, i8*}, {i32, i8*}* %".11", i32 0, i32 0
  %".13" = load i32, i32* %".12"
  %".14" = getelementptr {i32, i8*}, {i32, i8*}* %".11", i32 0, i32 1
  %".15" = load i8*, i8** %".14"
  %".16" = sext i32 %".13" to i64
  %".17" = call i8* @"malloc"(i64 %".16")
  call void @"llvm.memcpy.p0i8.p0i8.i64"(i8* %".17", i8* %".15", i64 %".16", i1 0)
  %".19" = call i64 @"rawutf8_cp_count"(i8* %".15", i64 %".16")
  %".20" = call i8* @"malloc"(i64 32)
  %".21" = bitcast i8* %".20" to {i64, i64, i8*, i64}*
  %".22" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".21", i32 0, i32 0
  store i64 %".16", i64* %".22"
  %".24" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".21", i32 0, i32 1
  store i64 %".16", i64* %".24"
  %".26" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".21", i32 0, i32 2
  store i8* %".17", i8** %".26"
  %".28" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".21", i32 0, i32 3
  store i64 %".19", i64* %".28"
  %".30" = bitcast {i64, i64, i8*, i64}* %".21" to i8*
  ret i8* %".30"
}

define i8* @"rawstr_to_cstr"(i8* %".1")
{
entry:
  %".3" = bitcast i8* %".1" to {i64, i64, i8*, i64}*
  %".4" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".3", i32 0, i32 0
  %".5" = load i64, i64* %".4"
  %".6" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".3", i32 0, i32 2
  %".7" = load i8*, i8** %".6"
  %".8" = add i64 %".5", 1
  %".9" = call i8* @"malloc"(i64 %".8")
  call void @"llvm.memcpy.p0i8.p0i8.i64"(i8* %".9", i8* %".7", i64 %".5", i1 0)
  %".11" = getelementptr i8, i8* %".9", i64 %".5"
  store i8 0, i8* %".11"
  ret i8* %".9"
}

define i64 @"rawstr_fnv"(i8* %".1")
{
entry:
  %".3" = bitcast i8* %".1" to {i64, i64, i8*, i64}*
  %".4" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".3", i32 0, i32 0
  %".5" = load i64, i64* %".4"
  %".6" = getelementptr {i64, i64, i8*, i64}, {i64, i64, i8*, i64}* %".3", i32 0, i32 2
  %".7" = load i8*, i8** %".6"
  %"fnv_i" = alloca i64
  %"fnv_h" = alloca i64
  store i64 0, i64* %"fnv_i"
  store i64 1469598103934665603, i64* %"fnv_h"
  br label %"fnv_cond"
fnv_cond:
  %".11" = load i64, i64* %"fnv_i"
  %".12" = icmp slt i64 %".11", %".5"
  br i1 %".12", label %"fnv_body", label %"fnv_done"
fnv_body:
  %".14" = getelementptr i8, i8* %".7", i64 %".11"
  %".15" = load i8, i8* %".14"
  %".16" = zext i8 %".15" to i64
  %".17" = load i64, i64* %"fnv_h"
  %".18" = xor i64 %".17", %".16"
  %".19" = mul i64 %".18", 1099511628211
  store i64 %".19", i64* %"fnv_h"
  %".21" = add i64 %".11", 1
  store i64 %".21", i64* %"fnv_i"
  br label %"fnv_cond"
fnv_done:
  %".24" = load i64, i64* %"fnv_h"
  ret i64 %".24"
}

define i64 @"rawdict_str_get"(i8* %".1", i8* %".2")
{
entry:
  %".4" = bitcast i8* %".1" to {i64, i64, i64, i64, i64*, i64*, i64*}*
  %".5" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".4", i32 0, i32 3
  %".6" = load i64, i64* %".5"
  %"sprobe_slot" = alloca i64
  %".7" = call i64 @"rawstr_fnv"(i8* %".2")
  %".8" = and i64 %".7", %".6"
  store i64 %".8", i64* %"sprobe_slot"
  br label %"probe_test"
probe_test:
  %".11" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".4", i32 0, i32 4
  %".12" = load i64*, i64** %".11"
  %".13" = load i64, i64* %"sprobe_slot"
  %".14" = getelementptr i64, i64* %".12", i64 %".13"
  %".15" = load i64, i64* %".14"
  %".16" = icmp eq i64 %".15", 0
  br i1 %".16", label %"miss", label %"probe_tomb"
probe_tomb:
  %".18" = icmp eq i64 %".15", -1
  br i1 %".18", label %"probe_step", label %"probe_match"
probe_match:
  %".20" = sub i64 %".15", 1
  %".21" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".4", i32 0, i32 5
  %".22" = load i64*, i64** %".21"
  %".23" = getelementptr i64, i64* %".22", i64 %".20"
  %".24" = load i64, i64* %".23"
  %".25" = inttoptr i64 %".24" to i8*
  %".26" = call i1 @"rawstr_eq"(i8* %".25", i8* %".2")
  br i1 %".26", label %"hit", label %"probe_step"
hit:
  %".28" = bitcast i8* %".1" to {i64, i64, i64, i64, i64*, i64*, i64*}*
  %".29" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".28", i32 0, i32 6
  %".30" = load i64*, i64** %".29"
  %".31" = getelementptr i64, i64* %".30", i64 %".20"
  %".32" = load i64, i64* %".31"
  ret i64 %".32"
probe_step:
  %".34" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".4", i32 0, i32 3
  %".35" = load i64, i64* %".34"
  %".36" = add i64 %".13", 1
  %".37" = and i64 %".36", %".35"
  store i64 %".37", i64* %"sprobe_slot"
  br label %"probe_test"
miss:
  %".40" = getelementptr [24 x i8], [24 x i8]* @"str.KeyError_3a_20key_20not_20found", i32 0, i32 0
  call void @"silu_panic"(i8* %".40")
  unreachable
}

define i64 @"rawdict_str_del"(i8* %".1", i8* %".2")
{
entry:
  %".4" = bitcast i8* %".1" to {i64, i64, i64, i64, i64*, i64*, i64*}*
  %".5" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".4", i32 0, i32 3
  %".6" = load i64, i64* %".5"
  %"sprobe_slot" = alloca i64
  %".7" = call i64 @"rawstr_fnv"(i8* %".2")
  %".8" = and i64 %".7", %".6"
  store i64 %".8", i64* %"sprobe_slot"
  br label %"probe_test"
probe_test:
  %".11" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".4", i32 0, i32 4
  %".12" = load i64*, i64** %".11"
  %".13" = load i64, i64* %"sprobe_slot"
  %".14" = getelementptr i64, i64* %".12", i64 %".13"
  %".15" = load i64, i64* %".14"
  %".16" = icmp eq i64 %".15", 0
  br i1 %".16", label %"miss", label %"probe_tomb"
probe_tomb:
  %".18" = icmp eq i64 %".15", -1
  br i1 %".18", label %"probe_step", label %"probe_match"
probe_match:
  %".20" = sub i64 %".15", 1
  %".21" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".4", i32 0, i32 5
  %".22" = load i64*, i64** %".21"
  %".23" = getelementptr i64, i64* %".22", i64 %".20"
  %".24" = load i64, i64* %".23"
  %".25" = inttoptr i64 %".24" to i8*
  %".26" = call i1 @"rawstr_eq"(i8* %".25", i8* %".2")
  br i1 %".26", label %"hit", label %"probe_step"
hit:
  %".28" = bitcast i8* %".1" to {i64, i64, i64, i64, i64*, i64*, i64*}*
  %".29" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".28", i32 0, i32 5
  %".30" = load i64*, i64** %".29"
  %".31" = getelementptr i64, i64* %".30", i64 %".20"
  %".32" = load i64, i64* %".31"
  %".33" = inttoptr i64 %".32" to i8*
  call void @"rawstr_free"(i8* %".33")
  %".35" = getelementptr i64, i64* %".30", i64 %".20"
  store i64 0, i64* %".35"
  %".37" = getelementptr i64, i64* %".12", i64 %".13"
  store i64 -1, i64* %".37"
  %".39" = bitcast i8* %".1" to {i64, i64, i64, i64, i64*, i64*, i64*}*
  %".40" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".39", i32 0, i32 0
  %".41" = load i64, i64* %".40"
  %".42" = sub i64 %".41", 1
  %".43" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".39", i32 0, i32 0
  store i64 %".42", i64* %".43"
  %".45" = bitcast i8* %".1" to {i64, i64, i64, i64, i64*, i64*, i64*}*
  %".46" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".45", i32 0, i32 6
  %".47" = load i64*, i64** %".46"
  %".48" = getelementptr i64, i64* %".47", i64 %".20"
  %".49" = load i64, i64* %".48"
  ret i64 %".49"
probe_step:
  %".51" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".4", i32 0, i32 3
  %".52" = load i64, i64* %".51"
  %".53" = add i64 %".13", 1
  %".54" = and i64 %".53", %".52"
  store i64 %".54", i64* %"sprobe_slot"
  br label %"probe_test"
miss:
  %".57" = getelementptr [24 x i8], [24 x i8]* @"str.KeyError_3a_20key_20not_20found", i32 0, i32 0
  call void @"silu_panic"(i8* %".57")
  unreachable
}

define i1 @"rawdict_str_has"(i8* %".1", i8* %".2")
{
entry:
  %".4" = bitcast i8* %".1" to {i64, i64, i64, i64, i64*, i64*, i64*}*
  %".5" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".4", i32 0, i32 3
  %".6" = load i64, i64* %".5"
  %"sprobe_slot" = alloca i64
  %".7" = call i64 @"rawstr_fnv"(i8* %".2")
  %".8" = and i64 %".7", %".6"
  store i64 %".8", i64* %"sprobe_slot"
  br label %"probe_test"
probe_test:
  %".11" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".4", i32 0, i32 4
  %".12" = load i64*, i64** %".11"
  %".13" = load i64, i64* %"sprobe_slot"
  %".14" = getelementptr i64, i64* %".12", i64 %".13"
  %".15" = load i64, i64* %".14"
  %".16" = icmp eq i64 %".15", 0
  br i1 %".16", label %"miss", label %"probe_tomb"
probe_tomb:
  %".18" = icmp eq i64 %".15", -1
  br i1 %".18", label %"probe_step", label %"probe_match"
probe_match:
  %".20" = sub i64 %".15", 1
  %".21" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".4", i32 0, i32 5
  %".22" = load i64*, i64** %".21"
  %".23" = getelementptr i64, i64* %".22", i64 %".20"
  %".24" = load i64, i64* %".23"
  %".25" = inttoptr i64 %".24" to i8*
  %".26" = call i1 @"rawstr_eq"(i8* %".25", i8* %".2")
  br i1 %".26", label %"hit", label %"probe_step"
hit:
  ret i1 1
probe_step:
  %".29" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".4", i32 0, i32 3
  %".30" = load i64, i64* %".29"
  %".31" = add i64 %".13", 1
  %".32" = and i64 %".31", %".30"
  store i64 %".32", i64* %"sprobe_slot"
  br label %"probe_test"
miss:
  ret i1 0
}

define i64 @"rawdict_str_get_or"(i8* %".1", i8* %".2", i64 %".3")
{
entry:
  %".5" = bitcast i8* %".1" to {i64, i64, i64, i64, i64*, i64*, i64*}*
  %".6" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".5", i32 0, i32 3
  %".7" = load i64, i64* %".6"
  %"sprobe_slot" = alloca i64
  %".8" = call i64 @"rawstr_fnv"(i8* %".2")
  %".9" = and i64 %".8", %".7"
  store i64 %".9", i64* %"sprobe_slot"
  br label %"probe_test"
probe_test:
  %".12" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".5", i32 0, i32 4
  %".13" = load i64*, i64** %".12"
  %".14" = load i64, i64* %"sprobe_slot"
  %".15" = getelementptr i64, i64* %".13", i64 %".14"
  %".16" = load i64, i64* %".15"
  %".17" = icmp eq i64 %".16", 0
  br i1 %".17", label %"miss", label %"probe_tomb"
probe_tomb:
  %".19" = icmp eq i64 %".16", -1
  br i1 %".19", label %"probe_step", label %"probe_match"
probe_match:
  %".21" = sub i64 %".16", 1
  %".22" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".5", i32 0, i32 5
  %".23" = load i64*, i64** %".22"
  %".24" = getelementptr i64, i64* %".23", i64 %".21"
  %".25" = load i64, i64* %".24"
  %".26" = inttoptr i64 %".25" to i8*
  %".27" = call i1 @"rawstr_eq"(i8* %".26", i8* %".2")
  br i1 %".27", label %"hit", label %"probe_step"
hit:
  %".29" = bitcast i8* %".1" to {i64, i64, i64, i64, i64*, i64*, i64*}*
  %".30" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".29", i32 0, i32 6
  %".31" = load i64*, i64** %".30"
  %".32" = getelementptr i64, i64* %".31", i64 %".21"
  %".33" = load i64, i64* %".32"
  ret i64 %".33"
probe_step:
  %".35" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".5", i32 0, i32 3
  %".36" = load i64, i64* %".35"
  %".37" = add i64 %".14", 1
  %".38" = and i64 %".37", %".36"
  store i64 %".38", i64* %"sprobe_slot"
  br label %"probe_test"
miss:
  ret i64 %".3"
}

define i64 @"rawdict_str_pop_or"(i8* %".1", i8* %".2", i64 %".3")
{
entry:
  %".5" = bitcast i8* %".1" to {i64, i64, i64, i64, i64*, i64*, i64*}*
  %".6" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".5", i32 0, i32 3
  %".7" = load i64, i64* %".6"
  %"sprobe_slot" = alloca i64
  %".8" = call i64 @"rawstr_fnv"(i8* %".2")
  %".9" = and i64 %".8", %".7"
  store i64 %".9", i64* %"sprobe_slot"
  br label %"probe_test"
probe_test:
  %".12" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".5", i32 0, i32 4
  %".13" = load i64*, i64** %".12"
  %".14" = load i64, i64* %"sprobe_slot"
  %".15" = getelementptr i64, i64* %".13", i64 %".14"
  %".16" = load i64, i64* %".15"
  %".17" = icmp eq i64 %".16", 0
  br i1 %".17", label %"miss", label %"probe_tomb"
probe_tomb:
  %".19" = icmp eq i64 %".16", -1
  br i1 %".19", label %"probe_step", label %"probe_match"
probe_match:
  %".21" = sub i64 %".16", 1
  %".22" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".5", i32 0, i32 5
  %".23" = load i64*, i64** %".22"
  %".24" = getelementptr i64, i64* %".23", i64 %".21"
  %".25" = load i64, i64* %".24"
  %".26" = inttoptr i64 %".25" to i8*
  %".27" = call i1 @"rawstr_eq"(i8* %".26", i8* %".2")
  br i1 %".27", label %"hit", label %"probe_step"
hit:
  %".29" = bitcast i8* %".1" to {i64, i64, i64, i64, i64*, i64*, i64*}*
  %".30" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".29", i32 0, i32 5
  %".31" = load i64*, i64** %".30"
  %".32" = getelementptr i64, i64* %".31", i64 %".21"
  %".33" = load i64, i64* %".32"
  %".34" = inttoptr i64 %".33" to i8*
  call void @"rawstr_free"(i8* %".34")
  %".36" = getelementptr i64, i64* %".31", i64 %".21"
  store i64 0, i64* %".36"
  %".38" = getelementptr i64, i64* %".13", i64 %".14"
  store i64 -1, i64* %".38"
  %".40" = bitcast i8* %".1" to {i64, i64, i64, i64, i64*, i64*, i64*}*
  %".41" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".40", i32 0, i32 0
  %".42" = load i64, i64* %".41"
  %".43" = sub i64 %".42", 1
  %".44" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".40", i32 0, i32 0
  store i64 %".43", i64* %".44"
  %".46" = bitcast i8* %".1" to {i64, i64, i64, i64, i64*, i64*, i64*}*
  %".47" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".46", i32 0, i32 6
  %".48" = load i64*, i64** %".47"
  %".49" = getelementptr i64, i64* %".48", i64 %".21"
  %".50" = load i64, i64* %".49"
  ret i64 %".50"
probe_step:
  %".52" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".5", i32 0, i32 3
  %".53" = load i64, i64* %".52"
  %".54" = add i64 %".14", 1
  %".55" = and i64 %".54", %".53"
  store i64 %".55", i64* %"sprobe_slot"
  br label %"probe_test"
miss:
  ret i64 %".3"
}

define void @"rawdict_str_reindex"(i8* %".1", i64 %".2")
{
entry:
  %".4" = bitcast i8* %".1" to {i64, i64, i64, i64, i64*, i64*, i64*}*
  %".5" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".4", i32 0, i32 4
  %".6" = load i64*, i64** %".5"
  %".7" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".4", i32 0, i32 5
  %".8" = load i64*, i64** %".7"
  %".9" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".4", i32 0, i32 6
  %".10" = load i64*, i64** %".9"
  %".11" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".4", i32 0, i32 1
  %".12" = load i64, i64* %".11"
  %".13" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".4", i32 0, i32 2
  %".14" = load i64, i64* %".13"
  %".15" = sub i64 %".2", 1
  %".16" = call i8* @"calloc"(i64 %".2", i64 8)
  %".17" = bitcast i8* %".16" to i64*
  %".18" = mul i64 %".14", 8
  %".19" = call i8* @"malloc"(i64 %".18")
  %".20" = bitcast i8* %".19" to i64*
  %".21" = call i8* @"malloc"(i64 %".18")
  %".22" = bitcast i8* %".21" to i64*
  %"sre_i" = alloca i64
  %"sre_live" = alloca i64
  %"sre_slot" = alloca i64
  store i64 0, i64* %"sre_i"
  store i64 0, i64* %"sre_live"
  br label %"scan_cond"
scan_cond:
  %".26" = load i64, i64* %"sre_i"
  %".27" = icmp slt i64 %".26", %".12"
  br i1 %".27", label %"scan_body", label %"scan_done"
scan_body:
  %".29" = getelementptr i64, i64* %".8", i64 %".26"
  %".30" = load i64, i64* %".29"
  %".31" = icmp ne i64 %".30", 0
  br i1 %".31", label %"place_start", label %"scan_step"
place_start:
  %".33" = getelementptr i64, i64* %".10", i64 %".26"
  %".34" = load i64, i64* %".33"
  %".35" = load i64, i64* %"sre_live"
  %".36" = getelementptr i64, i64* %".20", i64 %".35"
  store i64 %".30", i64* %".36"
  %".38" = getelementptr i64, i64* %".22", i64 %".35"
  store i64 %".34", i64* %".38"
  %".40" = inttoptr i64 %".30" to i8*
  %".41" = call i64 @"rawstr_fnv"(i8* %".40")
  %".42" = and i64 %".41", %".15"
  store i64 %".42", i64* %"sre_slot"
  br label %"place_probe"
place_probe:
  %".45" = load i64, i64* %"sre_slot"
  %".46" = getelementptr i64, i64* %".17", i64 %".45"
  %".47" = load i64, i64* %".46"
  %".48" = icmp ne i64 %".47", 0
  br i1 %".48", label %"place_step", label %"place_store"
place_store:
  %".50" = add i64 %".35", 1
  %".51" = getelementptr i64, i64* %".17", i64 %".45"
  store i64 %".50", i64* %".51"
  %".53" = add i64 %".35", 1
  store i64 %".53", i64* %"sre_live"
  br label %"scan_step"
place_step:
  %".56" = add i64 %".45", 1
  %".57" = and i64 %".56", %".15"
  store i64 %".57", i64* %"sre_slot"
  br label %"place_probe"
scan_step:
  %".60" = add i64 %".26", 1
  store i64 %".60", i64* %"sre_i"
  br label %"scan_cond"
scan_done:
  %".63" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".4", i32 0, i32 3
  store i64 %".15", i64* %".63"
  %".65" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".4", i32 0, i32 4
  store i64* %".17", i64** %".65"
  %".67" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".4", i32 0, i32 5
  store i64* %".20", i64** %".67"
  %".69" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".4", i32 0, i32 6
  store i64* %".22", i64** %".69"
  %".71" = load i64, i64* %"sre_live"
  %".72" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".4", i32 0, i32 1
  store i64 %".71", i64* %".72"
  %".74" = bitcast i64* %".6" to i8*
  call void @"free"(i8* %".74")
  %".76" = bitcast i64* %".8" to i8*
  call void @"free"(i8* %".76")
  %".78" = bitcast i64* %".10" to i8*
  call void @"free"(i8* %".78")
  ret void
}

define void @"rawdict_str_set"(i8* %".1", i8* %".2", i64 %".3")
{
entry:
  %".5" = bitcast i8* %".1" to {i64, i64, i64, i64, i64*, i64*, i64*}*
  %"rds_slot" = alloca i64
  %"rds_tomb" = alloca i64
  %"rds_size" = alloca i64
  br label %"probe_start"
rehash:
  %".7" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".5", i32 0, i32 0
  %".8" = load i64, i64* %".7"
  store i64 8, i64* %"rds_size"
  br label %"size_check"
size_check:
  %".11" = load i64, i64* %"rds_size"
  %".12" = add i64 %".8", 1
  %".13" = mul i64 %".12", 3
  %".14" = mul i64 %".11", 2
  %".15" = icmp sgt i64 %".13", %".14"
  br i1 %".15", label %"size_grow", label %"size_done"
size_grow:
  %".17" = mul i64 %".11", 2
  store i64 %".17", i64* %"rds_size"
  br label %"size_check"
size_done:
  %".20" = load i64, i64* %"rds_size"
  call void @"rawdict_str_reindex"(i8* %".1", i64 %".20")
  br label %"probe_start"
probe_start:
  store i64 -1, i64* %"rds_tomb"
  %".24" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".5", i32 0, i32 3
  %".25" = load i64, i64* %".24"
  %".26" = call i64 @"rawstr_fnv"(i8* %".2")
  %".27" = and i64 %".26", %".25"
  store i64 %".27", i64* %"rds_slot"
  br label %"probe_test"
probe_test:
  %".30" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".5", i32 0, i32 4
  %".31" = load i64*, i64** %".30"
  %".32" = load i64, i64* %"rds_slot"
  %".33" = getelementptr i64, i64* %".31", i64 %".32"
  %".34" = load i64, i64* %".33"
  %".35" = icmp eq i64 %".34", 0
  br i1 %".35", label %"insert_check", label %"probe_tomb"
probe_tomb:
  %".37" = icmp eq i64 %".34", -1
  br i1 %".37", label %"tomb_note", label %"probe_match"
tomb_note:
  %".39" = load i64, i64* %"rds_tomb"
  %".40" = icmp eq i64 %".39", -1
  br i1 %".40", label %"tomb_store", label %"probe_step"
tomb_store:
  store i64 %".32", i64* %"rds_tomb"
  br label %"probe_step"
probe_match:
  %".44" = sub i64 %".34", 1
  %".45" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".5", i32 0, i32 5
  %".46" = load i64*, i64** %".45"
  %".47" = getelementptr i64, i64* %".46", i64 %".44"
  %".48" = load i64, i64* %".47"
  %".49" = inttoptr i64 %".48" to i8*
  %".50" = call i1 @"rawstr_eq"(i8* %".49", i8* %".2")
  br i1 %".50", label %"overwrite", label %"probe_step"
overwrite:
  %".52" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".5", i32 0, i32 6
  %".53" = load i64*, i64** %".52"
  %".54" = getelementptr i64, i64* %".53", i64 %".44"
  store i64 %".3", i64* %".54"
  ret void
probe_step:
  %".57" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".5", i32 0, i32 3
  %".58" = load i64, i64* %".57"
  %".59" = add i64 %".32", 1
  %".60" = and i64 %".59", %".58"
  store i64 %".60", i64* %"rds_slot"
  br label %"probe_test"
insert_check:
  %".63" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".5", i32 0, i32 1
  %".64" = load i64, i64* %".63"
  %".65" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".5", i32 0, i32 3
  %".66" = load i64, i64* %".65"
  %".67" = add i64 %".64", 1
  %".68" = mul i64 %".67", 3
  %".69" = add i64 %".66", 1
  %".70" = mul i64 %".69", 2
  %".71" = icmp sgt i64 %".68", %".70"
  br i1 %".71", label %"rehash", label %"insert"
insert:
  %".73" = load i64, i64* %"rds_tomb"
  %".74" = icmp ne i64 %".73", -1
  %".75" = load i64, i64* %"rds_slot"
  %".76" = select  i1 %".74", i64 %".73", i64 %".75"
  store i64 %".76", i64* %"rds_slot"
  %".78" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".5", i32 0, i32 1
  %".79" = load i64, i64* %".78"
  %".80" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".5", i32 0, i32 2
  %".81" = load i64, i64* %".80"
  %".82" = icmp eq i64 %".79", %".81"
  br i1 %".82", label %"grow", label %"do_insert"
grow:
  %".84" = mul i64 %".81", 2
  %".85" = mul i64 %".84", 8
  %".86" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".5", i32 0, i32 5
  %".87" = load i64*, i64** %".86"
  %".88" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".5", i32 0, i32 6
  %".89" = load i64*, i64** %".88"
  %".90" = call i8* @"malloc"(i64 %".85")
  %".91" = bitcast i8* %".90" to i64*
  %".92" = call i8* @"malloc"(i64 %".85")
  %".93" = bitcast i8* %".92" to i64*
  %".94" = mul i64 %".79", 8
  %".95" = bitcast i64* %".91" to i8*
  %".96" = bitcast i64* %".87" to i8*
  call void @"llvm.memcpy.p0i8.p0i8.i64"(i8* %".95", i8* %".96", i64 %".94", i1 0)
  %".98" = bitcast i64* %".93" to i8*
  %".99" = bitcast i64* %".89" to i8*
  call void @"llvm.memcpy.p0i8.p0i8.i64"(i8* %".98", i8* %".99", i64 %".94", i1 0)
  %".101" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".5", i32 0, i32 2
  store i64 %".84", i64* %".101"
  %".103" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".5", i32 0, i32 5
  store i64* %".91", i64** %".103"
  %".105" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".5", i32 0, i32 6
  store i64* %".93", i64** %".105"
  %".107" = bitcast i64* %".87" to i8*
  call void @"free"(i8* %".107")
  %".109" = bitcast i64* %".89" to i8*
  call void @"free"(i8* %".109")
  br label %"do_insert"
do_insert:
  %".112" = load i64, i64* %"rds_slot"
  %".113" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".5", i32 0, i32 5
  %".114" = load i64*, i64** %".113"
  %".115" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".5", i32 0, i32 6
  %".116" = load i64*, i64** %".115"
  %".117" = call i8* @"rawstr_copy"(i8* %".2")
  %".118" = ptrtoint i8* %".117" to i64
  %".119" = getelementptr i64, i64* %".114", i64 %".79"
  store i64 %".118", i64* %".119"
  %".121" = getelementptr i64, i64* %".116", i64 %".79"
  store i64 %".3", i64* %".121"
  %".123" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".5", i32 0, i32 4
  %".124" = load i64*, i64** %".123"
  %".125" = add i64 %".79", 1
  %".126" = getelementptr i64, i64* %".124", i64 %".112"
  store i64 %".125", i64* %".126"
  %".128" = add i64 %".79", 1
  %".129" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".5", i32 0, i32 1
  store i64 %".128", i64* %".129"
  %".131" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".5", i32 0, i32 0
  %".132" = load i64, i64* %".131"
  %".133" = add i64 %".132", 1
  %".134" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".5", i32 0, i32 0
  store i64 %".133", i64* %".134"
  ret void
}

define i64 @"rawdict_str_setdefault"(i8* %".1", i8* %".2", i64 %".3")
{
entry:
  %".5" = bitcast i8* %".1" to {i64, i64, i64, i64, i64*, i64*, i64*}*
  %".6" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".5", i32 0, i32 3
  %".7" = load i64, i64* %".6"
  %"sprobe_slot" = alloca i64
  %".8" = call i64 @"rawstr_fnv"(i8* %".2")
  %".9" = and i64 %".8", %".7"
  store i64 %".9", i64* %"sprobe_slot"
  br label %"probe_test"
probe_test:
  %".12" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".5", i32 0, i32 4
  %".13" = load i64*, i64** %".12"
  %".14" = load i64, i64* %"sprobe_slot"
  %".15" = getelementptr i64, i64* %".13", i64 %".14"
  %".16" = load i64, i64* %".15"
  %".17" = icmp eq i64 %".16", 0
  br i1 %".17", label %"miss", label %"probe_tomb"
probe_tomb:
  %".19" = icmp eq i64 %".16", -1
  br i1 %".19", label %"probe_step", label %"probe_match"
probe_match:
  %".21" = sub i64 %".16", 1
  %".22" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".5", i32 0, i32 5
  %".23" = load i64*, i64** %".22"
  %".24" = getelementptr i64, i64* %".23", i64 %".21"
  %".25" = load i64, i64* %".24"
  %".26" = inttoptr i64 %".25" to i8*
  %".27" = call i1 @"rawstr_eq"(i8* %".26", i8* %".2")
  br i1 %".27", label %"hit", label %"probe_step"
hit:
  %".29" = bitcast i8* %".1" to {i64, i64, i64, i64, i64*, i64*, i64*}*
  %".30" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".29", i32 0, i32 6
  %".31" = load i64*, i64** %".30"
  %".32" = getelementptr i64, i64* %".31", i64 %".21"
  %".33" = load i64, i64* %".32"
  ret i64 %".33"
probe_step:
  %".35" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".5", i32 0, i32 3
  %".36" = load i64, i64* %".35"
  %".37" = add i64 %".14", 1
  %".38" = and i64 %".37", %".36"
  store i64 %".38", i64* %"sprobe_slot"
  br label %"probe_test"
miss:
  call void @"rawdict_str_set"(i8* %".1", i8* %".2", i64 %".3")
  ret i64 %".3"
}

define i8* @"rawdict_str_slotof"(i8* %".1", i8* %".2")
{
entry:
  %".4" = bitcast i8* %".1" to {i64, i64, i64, i64, i64*, i64*, i64*}*
  %".5" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".4", i32 0, i32 3
  %".6" = load i64, i64* %".5"
  %"sprobe_slot" = alloca i64
  %".7" = call i64 @"rawstr_fnv"(i8* %".2")
  %".8" = and i64 %".7", %".6"
  store i64 %".8", i64* %"sprobe_slot"
  br label %"probe_test"
probe_test:
  %".11" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".4", i32 0, i32 4
  %".12" = load i64*, i64** %".11"
  %".13" = load i64, i64* %"sprobe_slot"
  %".14" = getelementptr i64, i64* %".12", i64 %".13"
  %".15" = load i64, i64* %".14"
  %".16" = icmp eq i64 %".15", 0
  br i1 %".16", label %"miss", label %"probe_tomb"
probe_tomb:
  %".18" = icmp eq i64 %".15", -1
  br i1 %".18", label %"probe_step", label %"probe_match"
probe_match:
  %".20" = sub i64 %".15", 1
  %".21" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".4", i32 0, i32 5
  %".22" = load i64*, i64** %".21"
  %".23" = getelementptr i64, i64* %".22", i64 %".20"
  %".24" = load i64, i64* %".23"
  %".25" = inttoptr i64 %".24" to i8*
  %".26" = call i1 @"rawstr_eq"(i8* %".25", i8* %".2")
  br i1 %".26", label %"hit", label %"probe_step"
hit:
  %".28" = bitcast i8* %".1" to {i64, i64, i64, i64, i64*, i64*, i64*}*
  %".29" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".28", i32 0, i32 6
  %".30" = load i64*, i64** %".29"
  %".31" = getelementptr i64, i64* %".30", i64 %".20"
  %".32" = bitcast i64* %".31" to i8*
  ret i8* %".32"
probe_step:
  %".34" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".4", i32 0, i32 3
  %".35" = load i64, i64* %".34"
  %".36" = add i64 %".13", 1
  %".37" = and i64 %".36", %".35"
  store i64 %".37", i64* %"sprobe_slot"
  br label %"probe_test"
miss:
  %".40" = getelementptr [24 x i8], [24 x i8]* @"str.KeyError_3a_20key_20not_20found", i32 0, i32 0
  call void @"silu_panic"(i8* %".40")
  unreachable
}

define i8* @"rawdict_str_entry"(i8* %".1", i8* %".2", i64 %".3")
{
entry:
  %".5" = bitcast i8* %".1" to {i64, i64, i64, i64, i64*, i64*, i64*}*
  %".6" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".5", i32 0, i32 3
  %".7" = load i64, i64* %".6"
  %"sprobe_slot" = alloca i64
  %".8" = call i64 @"rawstr_fnv"(i8* %".2")
  %".9" = and i64 %".8", %".7"
  store i64 %".9", i64* %"sprobe_slot"
  br label %"probe_test"
probe_test:
  %".12" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".5", i32 0, i32 4
  %".13" = load i64*, i64** %".12"
  %".14" = load i64, i64* %"sprobe_slot"
  %".15" = getelementptr i64, i64* %".13", i64 %".14"
  %".16" = load i64, i64* %".15"
  %".17" = icmp eq i64 %".16", 0
  br i1 %".17", label %"miss", label %"probe_tomb"
probe_tomb:
  %".19" = icmp eq i64 %".16", -1
  br i1 %".19", label %"probe_step", label %"probe_match"
probe_match:
  %".21" = sub i64 %".16", 1
  %".22" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".5", i32 0, i32 5
  %".23" = load i64*, i64** %".22"
  %".24" = getelementptr i64, i64* %".23", i64 %".21"
  %".25" = load i64, i64* %".24"
  %".26" = inttoptr i64 %".25" to i8*
  %".27" = call i1 @"rawstr_eq"(i8* %".26", i8* %".2")
  br i1 %".27", label %"hit", label %"probe_step"
hit:
  %".29" = bitcast i8* %".1" to {i64, i64, i64, i64, i64*, i64*, i64*}*
  %".30" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".29", i32 0, i32 6
  %".31" = load i64*, i64** %".30"
  %".32" = getelementptr i64, i64* %".31", i64 %".21"
  %".33" = bitcast i64* %".32" to i8*
  ret i8* %".33"
probe_step:
  %".35" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".5", i32 0, i32 3
  %".36" = load i64, i64* %".35"
  %".37" = add i64 %".14", 1
  %".38" = and i64 %".37", %".36"
  store i64 %".38", i64* %"sprobe_slot"
  br label %"probe_test"
miss:
  call void @"rawdict_str_set"(i8* %".1", i8* %".2", i64 %".3")
  %".42" = call i8* @"rawdict_str_slotof"(i8* %".1", i8* %".2")
  ret i8* %".42"
}

define void @"rawdict_str_clear"(i8* %".1")
{
entry:
  %".3" = bitcast i8* %".1" to {i64, i64, i64, i64, i64*, i64*, i64*}*
  %".4" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".3", i32 0, i32 1
  %".5" = load i64, i64* %".4"
  %".6" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".3", i32 0, i32 5
  %".7" = load i64*, i64** %".6"
  %"rdc_i" = alloca i64
  store i64 0, i64* %"rdc_i"
  br label %"clear_cond"
clear_cond:
  %".10" = load i64, i64* %"rdc_i"
  %".11" = icmp slt i64 %".10", %".5"
  br i1 %".11", label %"clear_body", label %"clear_done"
clear_body:
  %".13" = getelementptr i64, i64* %".7", i64 %".10"
  %".14" = load i64, i64* %".13"
  %".15" = icmp eq i64 %".14", 0
  br i1 %".15", label %"clear_skip", label %"clear_free"
clear_done:
  call void @"rawdict_clear"(i8* %".1")
  ret void
clear_skip:
  %".20" = add i64 %".10", 1
  store i64 %".20", i64* %"rdc_i"
  br label %"clear_cond"
clear_free:
  %".17" = inttoptr i64 %".14" to i8*
  call void @"rawstr_free"(i8* %".17")
  br label %"clear_skip"
}

define {i32, i8*}* @"rawdict_to_pydict_si"(i8* %".1")
{
entry:
  %".3" = bitcast i8* %".1" to {i64, i64, i64, i64, i64*, i64*, i64*}*
  %".4" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".3", i32 0, i32 1
  %".5" = load i64, i64* %".4"
  %".6" = call {i32, i8*}* @"create_dict"()
  %"cvt_i" = alloca i64
  store i64 0, i64* %"cvt_i"
  br label %"cvt_check"
cvt_check:
  %".9" = load i64, i64* %"cvt_i"
  %".10" = icmp slt i64 %".9", %".5"
  br i1 %".10", label %"cvt_body", label %"cvt_done"
cvt_body:
  %".12" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".3", i32 0, i32 5
  %".13" = load i64*, i64** %".12"
  %".14" = getelementptr i64, i64* %".13", i64 %".9"
  %".15" = load i64, i64* %".14"
  %".16" = icmp ne i64 %".15", 0
  br i1 %".16", label %"cvt_emit", label %"cvt_step"
cvt_emit:
  %".18" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".3", i32 0, i32 6
  %".19" = load i64*, i64** %".18"
  %".20" = inttoptr i64 %".15" to i8*
  %".21" = call {i32, i8*}* @"rawstr_to_pystr"(i8* %".20")
  %".22" = getelementptr i64, i64* %".19", i64 %".9"
  %".23" = load i64, i64* %".22"
  %".24" = call {i32, i8*}* @"create_int"(i64 %".23")
  call void @"dict_set"({i32, i8*}* %".6", {i32, i8*}* %".21", {i32, i8*}* %".24")
  br label %"cvt_step"
cvt_step:
  %".27" = add i64 %".9", 1
  store i64 %".27", i64* %"cvt_i"
  br label %"cvt_check"
cvt_done:
  ret {i32, i8*}* %".6"
}

define {i32, i8*}* @"rawdict_to_pydict_sf"(i8* %".1")
{
entry:
  %".3" = bitcast i8* %".1" to {i64, i64, i64, i64, i64*, i64*, i64*}*
  %".4" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".3", i32 0, i32 1
  %".5" = load i64, i64* %".4"
  %".6" = call {i32, i8*}* @"create_dict"()
  %"cvt_i" = alloca i64
  store i64 0, i64* %"cvt_i"
  br label %"cvt_check"
cvt_check:
  %".9" = load i64, i64* %"cvt_i"
  %".10" = icmp slt i64 %".9", %".5"
  br i1 %".10", label %"cvt_body", label %"cvt_done"
cvt_body:
  %".12" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".3", i32 0, i32 5
  %".13" = load i64*, i64** %".12"
  %".14" = getelementptr i64, i64* %".13", i64 %".9"
  %".15" = load i64, i64* %".14"
  %".16" = icmp ne i64 %".15", 0
  br i1 %".16", label %"cvt_emit", label %"cvt_step"
cvt_emit:
  %".18" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".3", i32 0, i32 6
  %".19" = load i64*, i64** %".18"
  %".20" = inttoptr i64 %".15" to i8*
  %".21" = call {i32, i8*}* @"rawstr_to_pystr"(i8* %".20")
  %".22" = getelementptr i64, i64* %".19", i64 %".9"
  %".23" = load i64, i64* %".22"
  %".24" = bitcast i64 %".23" to double
  %".25" = call {i32, i8*}* @"create_float"(double %".24")
  call void @"dict_set"({i32, i8*}* %".6", {i32, i8*}* %".21", {i32, i8*}* %".25")
  br label %"cvt_step"
cvt_step:
  %".28" = add i64 %".9", 1
  store i64 %".28", i64* %"cvt_i"
  br label %"cvt_check"
cvt_done:
  ret {i32, i8*}* %".6"
}

define {i32, i8*}* @"rawdict_to_pydict_ss"(i8* %".1")
{
entry:
  %".3" = bitcast i8* %".1" to {i64, i64, i64, i64, i64*, i64*, i64*}*
  %".4" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".3", i32 0, i32 1
  %".5" = load i64, i64* %".4"
  %".6" = call {i32, i8*}* @"create_dict"()
  %"cvt_i" = alloca i64
  store i64 0, i64* %"cvt_i"
  br label %"cvt_check"
cvt_check:
  %".9" = load i64, i64* %"cvt_i"
  %".10" = icmp slt i64 %".9", %".5"
  br i1 %".10", label %"cvt_body", label %"cvt_done"
cvt_body:
  %".12" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".3", i32 0, i32 5
  %".13" = load i64*, i64** %".12"
  %".14" = getelementptr i64, i64* %".13", i64 %".9"
  %".15" = load i64, i64* %".14"
  %".16" = icmp ne i64 %".15", 0
  br i1 %".16", label %"cvt_emit", label %"cvt_step"
cvt_emit:
  %".18" = getelementptr {i64, i64, i64, i64, i64*, i64*, i64*}, {i64, i64, i64, i64, i64*, i64*, i64*}* %".3", i32 0, i32 6
  %".19" = load i64*, i64** %".18"
  %".20" = inttoptr i64 %".15" to i8*
  %".21" = call {i32, i8*}* @"rawstr_to_pystr"(i8* %".20")
  %".22" = getelementptr i64, i64* %".19", i64 %".9"
  %".23" = load i64, i64* %".22"
  %".24" = inttoptr i64 %".23" to i8*
  %".25" = call {i32, i8*}* @"rawstr_to_pystr"(i8* %".24")
  call void @"dict_set"({i32, i8*}* %".6", {i32, i8*}* %".21", {i32, i8*}* %".25")
  br label %"cvt_step"
cvt_step:
  %".28" = add i64 %".9", 1
  store i64 %".28", i64* %"cvt_i"
  br label %"cvt_check"
cvt_done:
  ret {i32, i8*}* %".6"
}

define {i32, i8*}* @"rawlist_str_to_pylist"(i8* %".1", i64 %".2")
{
entry:
  %".4" = bitcast i8* %".1" to {i64, i64, i8*}*
  %".5" = getelementptr {i64, i64, i8*}, {i64, i64, i8*}* %".4", i32 0, i32 2
  %".6" = load i8*, i8** %".5"
  %".7" = call {i32, i8*}* @"create_list"()
  %"cvt_i" = alloca i64
  store i64 0, i64* %"cvt_i"
  br label %"cvt_check"
cvt_check:
  %".10" = load i64, i64* %"cvt_i"
  %".11" = icmp slt i64 %".10", %".2"
  br i1 %".11", label %"cvt_body", label %"cvt_done"
cvt_body:
  %".13" = bitcast i8* %".6" to i64*
  %".14" = getelementptr i64, i64* %".13", i64 %".10"
  %".15" = load i64, i64* %".14"
  %".16" = inttoptr i64 %".15" to i8*
  %".17" = call {i32, i8*}* @"rawstr_to_pystr"(i8* %".16")
  %".18" = call {i32, i8*}* @"list_append"({i32, i8*}* %".7", {i32, i8*}* %".17")
  %".19" = add i64 %".10", 1
  store i64 %".19", i64* %"cvt_i"
  br label %"cvt_check"
cvt_done:
  ret {i32, i8*}* %".7"
}

define i8* @"pylist_to_rawlist_str"({i32, i8*}* %".1")
{
entry:
  %".3" = icmp eq {i32, i8*}* %".1", null
  br i1 %".3", label %"p2s_bad_tag", label %"p2s_is_list"
p2s_is_list:
  %".5" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 0
  %".6" = load i32, i32* %".5"
  %".7" = icmp eq i32 %".6", 4
  br i1 %".7", label %"p2s_ok", label %"p2s_bad_tag"
p2s_ok:
  %".9" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".10" = load i8*, i8** %".9"
  %".11" = bitcast i8* %".10" to {i64, i64, {i32, i8*}**}*
  %".12" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".11", i32 0, i32 0
  %".13" = load i64, i64* %".12"
  %".14" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".11", i32 0, i32 2
  %".15" = load {i32, i8*}**, {i32, i8*}*** %".14"
  %".16" = call i8* @"rawlist_new"(i64 8)
  %"p2s_i" = alloca i64
  store i64 0, i64* %"p2s_i"
  br label %"p2s_check"
p2s_check:
  %".19" = load i64, i64* %"p2s_i"
  %".20" = icmp slt i64 %".19", %".13"
  br i1 %".20", label %"p2s_body", label %"p2s_done"
p2s_body:
  %".22" = getelementptr {i32, i8*}*, {i32, i8*}** %".15", i64 %".19"
  %".23" = load {i32, i8*}*, {i32, i8*}** %".22"
  %".24" = call i8* @"pystr_to_rawstr"({i32, i8*}* %".23")
  %".25" = call i64 @"rawlist_str_push"(i8* %".16", i8* %".24")
  %".26" = add i64 %".19", 1
  store i64 %".26", i64* %"p2s_i"
  br label %"p2s_check"
p2s_done:
  ret i8* %".16"
p2s_bad_tag:
  %".30" = getelementptr [27 x i8], [27 x i8]* @"str.TypeError_3a_20expected_20a_20list", i32 0, i32 0
  call void @"silu_panic"(i8* %".30")
  unreachable
}

define void @"rawlist_get"(i8* %".1", i64 %".2", i8* %".3", i64 %".4")
{
entry:
  %".6" = bitcast i8* %".1" to {i64, i64, i8*}*
  %".7" = getelementptr {i64, i64, i8*}, {i64, i64, i8*}* %".6", i32 0, i32 0
  %".8" = load i64, i64* %".7"
  %".9" = icmp slt i64 %".2", 0
  br i1 %".9", label %"negative", label %"bounds"
bounds:
  %".13" = phi  i64 [%".2", %"entry"], [%".11", %"negative"]
  %".14" = icmp sge i64 %".13", 0
  %".15" = icmp slt i64 %".13", %".8"
  %".16" = and i1 %".14", %".15"
  br i1 %".16", label %"ok", label %"index_error"
negative:
  %".11" = add i64 %".2", %".8"
  br label %"bounds"
ok:
  %".21" = getelementptr {i64, i64, i8*}, {i64, i64, i8*}* %".6", i32 0, i32 2
  %".22" = load i8*, i8** %".21"
  %".23" = bitcast i8* %".22" to i64*
  %".24" = getelementptr i64, i64* %".23", i64 %".13"
  %".25" = load i64, i64* %".24"
  %".26" = bitcast i8* %".3" to i64*
  store i64 %".25", i64* %".26"
  ret void
index_error:
  %".18" = getelementptr [36 x i8], [36 x i8]* @"str.IndexError_3a_20list_20index_20out_20of_20range", i32 0, i32 0
  call void @"silu_panic"(i8* %".18")
  unreachable
}

define void @"rawlist_set"(i8* %".1", i64 %".2", i8* %".3", i64 %".4")
{
entry:
  %".6" = bitcast i8* %".1" to {i64, i64, i8*}*
  %".7" = getelementptr {i64, i64, i8*}, {i64, i64, i8*}* %".6", i32 0, i32 0
  %".8" = load i64, i64* %".7"
  %".9" = icmp slt i64 %".2", 0
  br i1 %".9", label %"negative", label %"bounds"
negative:
  %".11" = add i64 %".2", %".8"
  br label %"bounds"
bounds:
  %".13" = phi  i64 [%".2", %"entry"], [%".11", %"negative"]
  %".14" = icmp sge i64 %".13", 0
  %".15" = icmp slt i64 %".13", %".8"
  %".16" = and i1 %".14", %".15"
  br i1 %".16", label %"ok", label %"index_error"
ok:
  %".21" = getelementptr {i64, i64, i8*}, {i64, i64, i8*}* %".6", i32 0, i32 2
  %".22" = load i8*, i8** %".21"
  %".23" = bitcast i8* %".22" to i64*
  %".24" = getelementptr i64, i64* %".23", i64 %".13"
  %".25" = bitcast i8* %".3" to i64*
  %".26" = load i64, i64* %".25"
  store i64 %".26", i64* %".24"
  ret void
index_error:
  %".18" = getelementptr [47 x i8], [47 x i8]* @"str.IndexError_3a_20list_20assignment_20index_20out_20of_20range", i32 0, i32 0
  call void @"silu_panic"(i8* %".18")
  unreachable
}

define void @"rawlist_delete_at"(i8* %".1", i64 %".2")
{
entry:
  %".4" = bitcast i8* %".1" to {i64, i64, i8*}*
  %".5" = getelementptr {i64, i64, i8*}, {i64, i64, i8*}* %".4", i32 0, i32 0
  %".6" = load i64, i64* %".5"
  %".7" = icmp slt i64 %".2", 0
  br i1 %".7", label %"del_negative", label %"del_bounds"
del_negative:
  %".9" = add i64 %".2", %".6"
  br label %"del_bounds"
del_bounds:
  %".11" = phi  i64 [%".2", %"entry"], [%".9", %"del_negative"]
  %".12" = icmp sge i64 %".11", 0
  %".13" = icmp slt i64 %".11", %".6"
  %".14" = and i1 %".12", %".13"
  br i1 %".14", label %"del_ok", label %"del_index_error"
del_ok:
  %".19" = getelementptr {i64, i64, i8*}, {i64, i64, i8*}* %".4", i32 0, i32 2
  %".20" = load i8*, i8** %".19"
  %".21" = bitcast i8* %".20" to i64*
  %"del_i" = alloca i64
  store i64 %".11", i64* %"del_i"
  br label %"del_cond"
del_index_error:
  %".16" = getelementptr [47 x i8], [47 x i8]* @"str.IndexError_3a_20list_20assignment_20index_20out_20of_20range", i32 0, i32 0
  call void @"silu_panic"(i8* %".16")
  unreachable
del_cond:
  %".24" = load i64, i64* %"del_i"
  %".25" = add i64 %".24", 1
  %".26" = icmp slt i64 %".25", %".6"
  br i1 %".26", label %"del_body", label %"del_done"
del_body:
  %".28" = load i64, i64* %"del_i"
  %".29" = add i64 %".28", 1
  %".30" = getelementptr i64, i64* %".21", i64 %".29"
  %".31" = load i64, i64* %".30"
  %".32" = getelementptr i64, i64* %".21", i64 %".28"
  store i64 %".31", i64* %".32"
  %".34" = add i64 %".28", 1
  store i64 %".34", i64* %"del_i"
  br label %"del_cond"
del_done:
  %".37" = sub i64 %".6", 1
  %".38" = getelementptr {i64, i64, i8*}, {i64, i64, i8*}* %".4", i32 0, i32 0
  store i64 %".37", i64* %".38"
  %".40" = getelementptr i64, i64* %".21", i64 %".37"
  store i64 0, i64* %".40"
  ret void
}

define void @"rawlist_str_delete_at"(i8* %".1", i64 %".2")
{
entry:
  %".4" = bitcast i8* %".1" to {i64, i64, i8*}*
  %".5" = getelementptr {i64, i64, i8*}, {i64, i64, i8*}* %".4", i32 0, i32 0
  %".6" = load i64, i64* %".5"
  %".7" = icmp slt i64 %".2", 0
  br i1 %".7", label %"del_negative", label %"del_bounds"
del_negative:
  %".9" = add i64 %".2", %".6"
  br label %"del_bounds"
del_bounds:
  %".11" = phi  i64 [%".2", %"entry"], [%".9", %"del_negative"]
  %".12" = icmp sge i64 %".11", 0
  %".13" = icmp slt i64 %".11", %".6"
  %".14" = and i1 %".12", %".13"
  br i1 %".14", label %"del_ok", label %"del_index_error"
del_ok:
  %".19" = getelementptr {i64, i64, i8*}, {i64, i64, i8*}* %".4", i32 0, i32 2
  %".20" = load i8*, i8** %".19"
  %".21" = bitcast i8* %".20" to i64*
  %".22" = getelementptr i64, i64* %".21", i64 %".11"
  %".23" = load i64, i64* %".22"
  %".24" = inttoptr i64 %".23" to i8*
  call void @"rawstr_free"(i8* %".24")
  %"del_i" = alloca i64
  store i64 %".11", i64* %"del_i"
  br label %"del_cond"
del_index_error:
  %".16" = getelementptr [47 x i8], [47 x i8]* @"str.IndexError_3a_20list_20assignment_20index_20out_20of_20range", i32 0, i32 0
  call void @"silu_panic"(i8* %".16")
  unreachable
del_cond:
  %".28" = load i64, i64* %"del_i"
  %".29" = add i64 %".28", 1
  %".30" = icmp slt i64 %".29", %".6"
  br i1 %".30", label %"del_body", label %"del_done"
del_body:
  %".32" = load i64, i64* %"del_i"
  %".33" = add i64 %".32", 1
  %".34" = getelementptr i64, i64* %".21", i64 %".33"
  %".35" = load i64, i64* %".34"
  %".36" = getelementptr i64, i64* %".21", i64 %".32"
  store i64 %".35", i64* %".36"
  %".38" = add i64 %".32", 1
  store i64 %".38", i64* %"del_i"
  br label %"del_cond"
del_done:
  %".41" = sub i64 %".6", 1
  %".42" = getelementptr {i64, i64, i8*}, {i64, i64, i8*}* %".4", i32 0, i32 0
  store i64 %".41", i64* %".42"
  %".44" = getelementptr i64, i64* %".21", i64 %".41"
  store i64 0, i64* %".44"
  ret void
}

define {i32, i8*}* @"str_join_boxed"({i32, i8*}* %".1", {i32, i8*}* %".2")
{
entry:
  %".4" = getelementptr [5 x i8], [5 x i8]* @"str.join", i32 0, i32 0
  call void @"pyobj_require_tag"({i32, i8*}* %".1", i64 4, i8* %".4")
  %".6" = getelementptr [37 x i8], [37 x i8]* @"str.TypeError_3a_20can_20only_20join_20an_20iterable", i32 0, i32 0
  %".7" = icmp ne {i32, i8*}* %".2", null
  br i1 %".7", label %"sj_have", label %"sj_null"
sj_null:
  %".9" = getelementptr [1 x i8], [1 x i8]* @"str.", i32 0, i32 0
  call void @"pyobj_panic_fmt"({i32, i8*}* %".2", i8* %".6", i8* %".9")
  unreachable
sj_have:
  %".12" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 0
  %".13" = load i32, i32* %".12"
  %".14" = icmp eq i32 %".13", 4
  %".15" = icmp eq i32 %".13", 9
  %".16" = or i1 %".14", %".15"
  br i1 %".16", label %"sjoin_ok", label %"sjoin_bad"
sjoin_ok:
  %".22" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".23" = load i8*, i8** %".22"
  %".24" = bitcast i8* %".23" to {i32, i8*}*
  %".25" = getelementptr {i32, i8*}, {i32, i8*}* %".24", i32 0, i32 0
  %".26" = load i32, i32* %".25"
  %".27" = getelementptr {i32, i8*}, {i32, i8*}* %".24", i32 0, i32 1
  %".28" = load i8*, i8** %".27"
  %".29" = sext i32 %".26" to i64
  %".30" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 1
  %".31" = load i8*, i8** %".30"
  %".32" = bitcast i8* %".31" to {i64, i64, {i32, i8*}**}*
  %".33" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".32", i32 0, i32 0
  %".34" = load i64, i64* %".33"
  %".35" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".32", i32 0, i32 2
  %".36" = load {i32, i8*}**, {i32, i8*}*** %".35"
  %"sjoin_total" = alloca i64
  store i64 0, i64* %"sjoin_total"
  %"sjoin_sz_i" = alloca i64
  store i64 0, i64* %"sjoin_sz_i"
  br label %"sjoin_sz_cond"
sjoin_bad:
  %".18" = getelementptr [54 x i8], [54 x i8]* @"str.TypeError_3a_20can_20only_20join_20an_20iterable_20of_20str_2c_20not_20_27_25s_27", i32 0, i32 0
  %".19" = getelementptr [1 x i8], [1 x i8]* @"str.", i32 0, i32 0
  call void @"pyobj_panic_fmt"({i32, i8*}* %".2", i8* %".18", i8* %".19")
  unreachable
sjoin_sz_cond:
  %".40" = load i64, i64* %"sjoin_sz_i"
  %".41" = icmp slt i64 %".40", %".34"
  br i1 %".41", label %"sjoin_sz_body", label %"sjoin_sz_done"
sjoin_sz_body:
  %".43" = load i64, i64* %"sjoin_sz_i"
  %".44" = getelementptr {i32, i8*}*, {i32, i8*}** %".36", i64 %".43"
  %".45" = load {i32, i8*}*, {i32, i8*}** %".44"
  call void @"pyobj_str_arg"({i32, i8*}* %".45")
  %".47" = getelementptr {i32, i8*}, {i32, i8*}* %".45", i32 0, i32 1
  %".48" = load i8*, i8** %".47"
  %".49" = bitcast i8* %".48" to {i32, i8*}*
  %".50" = getelementptr {i32, i8*}, {i32, i8*}* %".49", i32 0, i32 0
  %".51" = load i32, i32* %".50"
  %".52" = getelementptr {i32, i8*}, {i32, i8*}* %".49", i32 0, i32 1
  %".53" = load i8*, i8** %".52"
  %".54" = sext i32 %".51" to i64
  %".55" = add i64 %".43", 1
  %".56" = icmp slt i64 %".55", %".34"
  %".57" = add i64 %".54", %".29"
  %".58" = select  i1 %".56", i64 %".57", i64 %".54"
  %".59" = load i64, i64* %"sjoin_total"
  %".60" = add i64 %".59", %".58"
  store i64 %".60", i64* %"sjoin_total"
  %".62" = load i64, i64* %"sjoin_sz_i"
  %".63" = add i64 %".62", 1
  store i64 %".63", i64* %"sjoin_sz_i"
  br label %"sjoin_sz_cond"
sjoin_sz_done:
  %".66" = load i64, i64* %"sjoin_total"
  %".67" = call i8* @"malloc"(i64 %".66")
  %"sjoin_out" = alloca i8*
  store i8* %".67", i8** %"sjoin_out"
  %"sjoin_cp_i" = alloca i64
  store i64 0, i64* %"sjoin_cp_i"
  br label %"sjoin_cp_cond"
sjoin_cp_cond:
  %".71" = load i64, i64* %"sjoin_cp_i"
  %".72" = icmp slt i64 %".71", %".34"
  br i1 %".72", label %"sjoin_cp_body", label %"sjoin_cp_done"
sjoin_cp_body:
  %".74" = load i64, i64* %"sjoin_cp_i"
  %".75" = icmp sgt i64 %".74", 0
  %".76" = load i8*, i8** %"sjoin_out"
  %".77" = getelementptr i8, i8* %".76", i64 %".29"
  %".78" = select  i1 %".75", i8* %".77", i8* %".76"
  br i1 %".75", label %"sjoin_sep", label %"sjoin_item"
sjoin_cp_done:
  %".99" = call i8* @"rawstr_new_copy"(i8* %".67", i64 %".66")
  %".100" = call {i32, i8*}* @"rawstr_to_pystr"(i8* %".99")
  ret {i32, i8*}* %".100"
sjoin_sep:
  call void @"llvm.memcpy.p0i8.p0i8.i64"(i8* %".76", i8* %".28", i64 %".29", i1 0)
  br label %"sjoin_item"
sjoin_item:
  %".82" = getelementptr {i32, i8*}*, {i32, i8*}** %".36", i64 %".74"
  %".83" = load {i32, i8*}*, {i32, i8*}** %".82"
  %".84" = getelementptr {i32, i8*}, {i32, i8*}* %".83", i32 0, i32 1
  %".85" = load i8*, i8** %".84"
  %".86" = bitcast i8* %".85" to {i32, i8*}*
  %".87" = getelementptr {i32, i8*}, {i32, i8*}* %".86", i32 0, i32 0
  %".88" = load i32, i32* %".87"
  %".89" = getelementptr {i32, i8*}, {i32, i8*}* %".86", i32 0, i32 1
  %".90" = load i8*, i8** %".89"
  %".91" = sext i32 %".88" to i64
  call void @"llvm.memcpy.p0i8.p0i8.i64"(i8* %".78", i8* %".90", i64 %".91", i1 0)
  %".93" = getelementptr i8, i8* %".78", i64 %".91"
  store i8* %".93", i8** %"sjoin_out"
  %".95" = load i64, i64* %"sjoin_cp_i"
  %".96" = add i64 %".95", 1
  store i64 %".96", i64* %"sjoin_cp_i"
  br label %"sjoin_cp_cond"
}

@"str.join" = constant [5 x i8] c"join\00"
@"str.TypeError_3a_20can_20only_20join_20an_20iterable" = constant [37 x i8] c"TypeError: can only join an iterable\00"
@"str.TypeError_3a_20can_20only_20join_20an_20iterable_20of_20str_2c_20not_20_27_25s_27" = constant [54 x i8] c"TypeError: can only join an iterable of str, not '%s'\00"
define void @"pylist_replace_from_rawlist"({i32, i8*}* %".1", i8* %".2", i64 %".3")
{
entry:
  %".5" = bitcast i8* %".2" to {i64, i64, i8*}*
  %".6" = getelementptr {i64, i64, i8*}, {i64, i64, i8*}* %".5", i32 0, i32 0
  %".7" = load i64, i64* %".6"
  %".8" = getelementptr {i64, i64, i8*}, {i64, i64, i8*}* %".5", i32 0, i32 2
  %".9" = load i8*, i8** %".8"
  %".10" = bitcast i8* %".9" to i64*
  %".11" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".12" = load i8*, i8** %".11"
  %".13" = bitcast i8* %".12" to {i64, i64, {i32, i8*}**}*
  %".14" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".13", i32 0, i32 0
  %".15" = load i64, i64* %".14"
  %".16" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".13", i32 0, i32 2
  %".17" = load {i32, i8*}**, {i32, i8*}*** %".16"
  %".18" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".13", i32 0, i32 1
  %".19" = load i64, i64* %".18"
  %".20" = icmp sgt i64 %".7", %".19"
  br i1 %".20", label %"rlr_grow", label %"rlr_init"
rlr_grow:
  %".22" = mul i64 %".19", 2
  %".23" = icmp slt i64 %".22", %".7"
  %".24" = select  i1 %".23", i64 %".7", i64 %".22"
  %".25" = mul i64 %".24", 8
  %".26" = call i8* @"malloc"(i64 %".25")
  %".27" = bitcast i8* %".26" to {i32, i8*}**
  %".28" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".13", i32 0, i32 1
  store i64 %".24", i64* %".28"
  %".30" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".13", i32 0, i32 2
  store {i32, i8*}** %".27", {i32, i8*}*** %".30"
  br label %"rlr_init"
rlr_init:
  %"rlr_i" = alloca i64
  store i64 0, i64* %"rlr_i"
  br label %"rlr_check"
rlr_check:
  %".35" = load i64, i64* %"rlr_i"
  %".36" = icmp slt i64 %".35", %".7"
  br i1 %".36", label %"rlr_body", label %"rlr_done"
rlr_body:
  %".38" = getelementptr i64, i64* %".10", i64 %".35"
  %".39" = load i64, i64* %".38"
  %".40" = icmp eq i64 %".3", 0
  br i1 %".40", label %"rlr_int", label %"rlr_had"
rlr_int:
  %".42" = call {i32, i8*}* @"create_int"(i64 %".39")
  br label %"rlr_store"
rlr_had:
  %".44" = icmp slt i64 %".35", %".15"
  br i1 %".44", label %"rlr_tag", label %"rlr_make"
rlr_tag:
  %".46" = getelementptr {i32, i8*}*, {i32, i8*}** %".17", i64 %".35"
  %".47" = load {i32, i8*}*, {i32, i8*}** %".46"
  %".48" = icmp ne {i32, i8*}* %".47", null
  br i1 %".48", label %"rlr_tag_ok", label %"rlr_make"
rlr_same:
  %".54" = call i8* @"pyobj_instance_ptr"({i32, i8*}* %".47")
  %".55" = ptrtoint i8* %".54" to i64
  %".56" = icmp eq i64 %".55", %".39"
  br i1 %".56", label %"rlr_keep", label %"rlr_make"
rlr_keep:
  br label %"rlr_store"
rlr_make:
  %".59" = inttoptr i64 %".39" to i8*
  %".60" = call {i32, i8*}* @"pyobj_make_instance"(i64 %".3", i8* %".59")
  br label %"rlr_store"
rlr_store:
  %".62" = phi  {i32, i8*}* [%".42", %"rlr_int"], [%".47", %"rlr_keep"], [%".60", %"rlr_make"]
  %".63" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".13", i32 0, i32 2
  %".64" = load {i32, i8*}**, {i32, i8*}*** %".63"
  %".65" = getelementptr {i32, i8*}*, {i32, i8*}** %".64", i64 %".35"
  store {i32, i8*}* %".62", {i32, i8*}** %".65"
  %".67" = add i64 %".35", 1
  store i64 %".67", i64* %"rlr_i"
  br label %"rlr_check"
rlr_done:
  %".70" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".13", i32 0, i32 0
  store i64 %".7", i64* %".70"
  ret void
rlr_tag_ok:
  %".50" = getelementptr {i32, i8*}, {i32, i8*}* %".47", i32 0, i32 0
  %".51" = load i32, i32* %".50"
  %".52" = icmp eq i32 %".51", 6
  br i1 %".52", label %"rlr_same", label %"rlr_make"
}

define void @"pylist_replace_from_rawlist_str"({i32, i8*}* %".1", i8* %".2")
{
entry:
  %".4" = bitcast i8* %".2" to {i64, i64, i8*}*
  %".5" = getelementptr {i64, i64, i8*}, {i64, i64, i8*}* %".4", i32 0, i32 0
  %".6" = load i64, i64* %".5"
  %".7" = getelementptr {i64, i64, i8*}, {i64, i64, i8*}* %".4", i32 0, i32 2
  %".8" = load i8*, i8** %".7"
  %".9" = bitcast i8* %".8" to i64*
  %".10" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".11" = load i8*, i8** %".10"
  %".12" = bitcast i8* %".11" to {i64, i64, {i32, i8*}**}*
  %".13" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".12", i32 0, i32 1
  %".14" = load i64, i64* %".13"
  %".15" = icmp sgt i64 %".6", %".14"
  br i1 %".15", label %"rls_grow", label %"rls_init"
rls_grow:
  %".17" = mul i64 %".14", 2
  %".18" = icmp slt i64 %".17", %".6"
  %".19" = select  i1 %".18", i64 %".6", i64 %".17"
  %".20" = mul i64 %".19", 8
  %".21" = call i8* @"malloc"(i64 %".20")
  %".22" = bitcast i8* %".21" to {i32, i8*}**
  %".23" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".12", i32 0, i32 1
  store i64 %".19", i64* %".23"
  %".25" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".12", i32 0, i32 2
  store {i32, i8*}** %".22", {i32, i8*}*** %".25"
  br label %"rls_init"
rls_init:
  %"rls_i" = alloca i64
  store i64 0, i64* %"rls_i"
  br label %"rls_check"
rls_check:
  %".30" = load i64, i64* %"rls_i"
  %".31" = icmp slt i64 %".30", %".6"
  br i1 %".31", label %"rls_body", label %"rls_done"
rls_body:
  %".33" = getelementptr i64, i64* %".9", i64 %".30"
  %".34" = load i64, i64* %".33"
  %".35" = inttoptr i64 %".34" to i8*
  %".36" = call {i32, i8*}* @"rawstr_to_pystr"(i8* %".35")
  %".37" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".12", i32 0, i32 2
  %".38" = load {i32, i8*}**, {i32, i8*}*** %".37"
  %".39" = getelementptr {i32, i8*}*, {i32, i8*}** %".38", i64 %".30"
  store {i32, i8*}* %".36", {i32, i8*}** %".39"
  %".41" = add i64 %".30", 1
  store i64 %".41", i64* %"rls_i"
  br label %"rls_check"
rls_done:
  %".44" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".12", i32 0, i32 0
  store i64 %".6", i64* %".44"
  ret void
}

define void @"rawlist_replace_from_pylist"(i8* %".1", {i32, i8*}* %".2", i64 %".3", i8* %".4")
{
entry:
  %".6" = icmp eq {i32, i8*}* %".2", null
  br i1 %".6", label %"rpr_bad_tag", label %"rpr_is_list"
rpr_is_list:
  %".8" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 0
  %".9" = load i32, i32* %".8"
  %".10" = icmp eq i32 %".9", 4
  br i1 %".10", label %"rpr_ok", label %"rpr_bad_tag"
rpr_ok:
  %".12" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 1
  %".13" = load i8*, i8** %".12"
  %".14" = bitcast i8* %".13" to {i64, i64, {i32, i8*}**}*
  %".15" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".14", i32 0, i32 0
  %".16" = load i64, i64* %".15"
  %".17" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".14", i32 0, i32 2
  %".18" = load {i32, i8*}**, {i32, i8*}*** %".17"
  %".19" = bitcast i8* %".1" to {i64, i64, i8*}*
  %".20" = getelementptr {i64, i64, i8*}, {i64, i64, i8*}* %".19", i32 0, i32 1
  %".21" = load i64, i64* %".20"
  %".22" = icmp sgt i64 %".16", %".21"
  br i1 %".22", label %"rpr_grow", label %"rpr_init"
rpr_grow:
  %".24" = mul i64 %".21", 2
  %".25" = icmp slt i64 %".24", %".16"
  %".26" = select  i1 %".25", i64 %".16", i64 %".24"
  %".27" = mul i64 %".26", 8
  %".28" = call i8* @"malloc"(i64 %".27")
  %".29" = getelementptr {i64, i64, i8*}, {i64, i64, i8*}* %".19", i32 0, i32 1
  store i64 %".26", i64* %".29"
  %".31" = getelementptr {i64, i64, i8*}, {i64, i64, i8*}* %".19", i32 0, i32 2
  store i8* %".28", i8** %".31"
  br label %"rpr_init"
rpr_init:
  %"rpr_i" = alloca i64
  store i64 0, i64* %"rpr_i"
  br label %"rpr_check"
rpr_check:
  %".36" = load i64, i64* %"rpr_i"
  %".37" = icmp slt i64 %".36", %".16"
  br i1 %".37", label %"rpr_body", label %"rpr_done"
rpr_body:
  %".39" = getelementptr {i32, i8*}*, {i32, i8*}** %".18", i64 %".36"
  %".40" = load {i32, i8*}*, {i32, i8*}** %".39"
  %".41" = icmp eq {i32, i8*}* %".40", null
  br i1 %".41", label %"rpr_bad_elem", label %"rpr_tag"
rpr_tag:
  %".43" = icmp ne i64 %".3", 0
  br i1 %".43", label %"rpr_inst", label %"rpr_data"
rpr_data:
  %".51" = getelementptr {i32, i8*}, {i32, i8*}* %".40", i32 0, i32 0
  %".52" = load i32, i32* %".51"
  %".53" = getelementptr {i32, i8*}, {i32, i8*}* %".40", i32 0, i32 1
  %".54" = load i8*, i8** %".53"
  %".55" = icmp eq i32 %".52", 0
  %".56" = icmp eq i32 %".52", 3
  %".57" = icmp eq i32 %".52", 6
  %".58" = or i1 %".56", %".57"
  %".59" = or i1 %".55", %".58"
  br i1 %".59", label %"rpr_word", label %"rpr_bad_elem"
rpr_inst:
  %".45" = call i64 @"pyobj_instance_cid"({i32, i8*}* %".40")
  %".46" = icmp eq i64 %".45", %".3"
  br i1 %".46", label %"rpr_inst_word", label %"rpr_bad_elem"
rpr_inst_word:
  %".48" = call i8* @"pyobj_instance_ptr"({i32, i8*}* %".40")
  %".49" = ptrtoint i8* %".48" to i64
  br label %"rpr_store"
rpr_word:
  %".61" = icmp eq i32 %".52", 6
  %".62" = bitcast i8* %".54" to {i64, i8*}*
  %".63" = getelementptr {i64, i8*}, {i64, i8*}* %".62", i32 0, i32 1
  %".64" = bitcast i8** %".63" to i64*
  %".65" = bitcast i8* %".54" to i64*
  %".66" = select  i1 %".61", i64* %".64", i64* %".65"
  %".67" = load i64, i64* %".66"
  br label %"rpr_store"
rpr_store:
  %".69" = phi  i64 [%".49", %"rpr_inst_word"], [%".67", %"rpr_word"]
  %".70" = getelementptr {i64, i64, i8*}, {i64, i64, i8*}* %".19", i32 0, i32 2
  %".71" = load i8*, i8** %".70"
  %".72" = bitcast i8* %".71" to i64*
  %".73" = getelementptr i64, i64* %".72", i64 %".36"
  store i64 %".69", i64* %".73"
  %".75" = add i64 %".36", 1
  store i64 %".75", i64* %"rpr_i"
  br label %"rpr_check"
rpr_done:
  %".78" = getelementptr {i64, i64, i8*}, {i64, i64, i8*}* %".19", i32 0, i32 0
  store i64 %".16", i64* %".78"
  ret void
rpr_bad_elem:
  call void @"silu_panic"(i8* %".4")
  unreachable
rpr_bad_tag:
  %".83" = getelementptr [27 x i8], [27 x i8]* @"str.TypeError_3a_20expected_20a_20list", i32 0, i32 0
  call void @"silu_panic"(i8* %".83")
  unreachable
}

define void @"rawlist_replace_from_pylist_f64"(i8* %".1", {i32, i8*}* %".2")
{
entry:
  %".4" = icmp eq {i32, i8*}* %".2", null
  br i1 %".4", label %"rpf_bad_tag", label %"rpf_is_list"
rpf_is_list:
  %".6" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 0
  %".7" = load i32, i32* %".6"
  %".8" = icmp eq i32 %".7", 4
  br i1 %".8", label %"rpf_ok", label %"rpf_bad_tag"
rpf_ok:
  %".10" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 1
  %".11" = load i8*, i8** %".10"
  %".12" = bitcast i8* %".11" to {i64, i64, {i32, i8*}**}*
  %".13" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".12", i32 0, i32 0
  %".14" = load i64, i64* %".13"
  %".15" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".12", i32 0, i32 2
  %".16" = load {i32, i8*}**, {i32, i8*}*** %".15"
  %".17" = bitcast i8* %".1" to {i64, i64, i8*}*
  %".18" = getelementptr {i64, i64, i8*}, {i64, i64, i8*}* %".17", i32 0, i32 1
  %".19" = load i64, i64* %".18"
  %".20" = icmp sgt i64 %".14", %".19"
  br i1 %".20", label %"rpf_grow", label %"rpf_init"
rpf_grow:
  %".22" = mul i64 %".19", 2
  %".23" = icmp slt i64 %".22", %".14"
  %".24" = select  i1 %".23", i64 %".14", i64 %".22"
  %".25" = mul i64 %".24", 8
  %".26" = call i8* @"malloc"(i64 %".25")
  %".27" = getelementptr {i64, i64, i8*}, {i64, i64, i8*}* %".17", i32 0, i32 1
  store i64 %".24", i64* %".27"
  %".29" = getelementptr {i64, i64, i8*}, {i64, i64, i8*}* %".17", i32 0, i32 2
  store i8* %".26", i8** %".29"
  br label %"rpf_init"
rpf_init:
  %"rpf_i" = alloca i64
  store i64 0, i64* %"rpf_i"
  br label %"rpf_check"
rpf_check:
  %".34" = load i64, i64* %"rpf_i"
  %".35" = icmp slt i64 %".34", %".14"
  br i1 %".35", label %"rpf_body", label %"rpf_done"
rpf_body:
  %".37" = getelementptr {i32, i8*}*, {i32, i8*}** %".16", i64 %".34"
  %".38" = load {i32, i8*}*, {i32, i8*}** %".37"
  %".39" = call double @"unbox_float"({i32, i8*}* %".38")
  %".40" = bitcast double %".39" to i64
  %".41" = getelementptr {i64, i64, i8*}, {i64, i64, i8*}* %".17", i32 0, i32 2
  %".42" = load i8*, i8** %".41"
  %".43" = bitcast i8* %".42" to i64*
  %".44" = getelementptr i64, i64* %".43", i64 %".34"
  store i64 %".40", i64* %".44"
  %".46" = add i64 %".34", 1
  store i64 %".46", i64* %"rpf_i"
  br label %"rpf_check"
rpf_done:
  %".49" = getelementptr {i64, i64, i8*}, {i64, i64, i8*}* %".17", i32 0, i32 0
  store i64 %".14", i64* %".49"
  ret void
rpf_bad_tag:
  %".52" = getelementptr [27 x i8], [27 x i8]* @"str.TypeError_3a_20expected_20a_20list", i32 0, i32 0
  call void @"silu_panic"(i8* %".52")
  unreachable
}

define void @"rawlist_replace_from_pylist_str"(i8* %".1", {i32, i8*}* %".2")
{
entry:
  %".4" = icmp eq {i32, i8*}* %".2", null
  br i1 %".4", label %"rps_bad_tag", label %"rps_is_list"
rps_is_list:
  %".6" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 0
  %".7" = load i32, i32* %".6"
  %".8" = icmp eq i32 %".7", 4
  br i1 %".8", label %"rps_ok", label %"rps_bad_tag"
rps_ok:
  %".10" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 1
  %".11" = load i8*, i8** %".10"
  %".12" = bitcast i8* %".11" to {i64, i64, {i32, i8*}**}*
  %".13" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".12", i32 0, i32 0
  %".14" = load i64, i64* %".13"
  %".15" = getelementptr {i64, i64, {i32, i8*}**}, {i64, i64, {i32, i8*}**}* %".12", i32 0, i32 2
  %".16" = load {i32, i8*}**, {i32, i8*}*** %".15"
  %".17" = bitcast i8* %".1" to {i64, i64, i8*}*
  %".18" = getelementptr {i64, i64, i8*}, {i64, i64, i8*}* %".17", i32 0, i32 0
  %".19" = load i64, i64* %".18"
  %".20" = getelementptr {i64, i64, i8*}, {i64, i64, i8*}* %".17", i32 0, i32 2
  %".21" = load i8*, i8** %".20"
  %".22" = bitcast i8* %".21" to i8**
  %".23" = getelementptr {i64, i64, i8*}, {i64, i64, i8*}* %".17", i32 0, i32 1
  %".24" = load i64, i64* %".23"
  %"rps_d" = alloca i64
  store i64 0, i64* %"rps_d"
  br label %"rps_drop_check"
rps_drop_check:
  %".27" = load i64, i64* %"rps_d"
  %".28" = icmp slt i64 %".27", %".19"
  br i1 %".28", label %"rps_drop_body", label %"rps_drop_done"
rps_drop_body:
  %".30" = getelementptr i8*, i8** %".22", i64 %".27"
  %".31" = load i8*, i8** %".30"
  call void @"rawstr_free"(i8* %".31")
  %".33" = add i64 %".27", 1
  store i64 %".33", i64* %"rps_d"
  br label %"rps_drop_check"
rps_drop_done:
  %".36" = icmp sgt i64 %".14", %".24"
  br i1 %".36", label %"rps_grow", label %"rps_init"
rps_grow:
  %".38" = mul i64 %".24", 2
  %".39" = icmp slt i64 %".38", %".14"
  %".40" = select  i1 %".39", i64 %".14", i64 %".38"
  %".41" = mul i64 %".40", 8
  %".42" = call i8* @"malloc"(i64 %".41")
  %".43" = getelementptr {i64, i64, i8*}, {i64, i64, i8*}* %".17", i32 0, i32 1
  store i64 %".40", i64* %".43"
  %".45" = getelementptr {i64, i64, i8*}, {i64, i64, i8*}* %".17", i32 0, i32 2
  store i8* %".42", i8** %".45"
  br label %"rps_init"
rps_init:
  %"rps_i" = alloca i64
  store i64 0, i64* %"rps_i"
  br label %"rps_check"
rps_check:
  %".50" = load i64, i64* %"rps_i"
  %".51" = icmp slt i64 %".50", %".14"
  br i1 %".51", label %"rps_body", label %"rps_done"
rps_body:
  %".53" = getelementptr {i32, i8*}*, {i32, i8*}** %".16", i64 %".50"
  %".54" = load {i32, i8*}*, {i32, i8*}** %".53"
  %".55" = call i8* @"pystr_to_rawstr"({i32, i8*}* %".54")
  %".56" = getelementptr {i64, i64, i8*}, {i64, i64, i8*}* %".17", i32 0, i32 2
  %".57" = load i8*, i8** %".56"
  %".58" = bitcast i8* %".57" to i8**
  %".59" = getelementptr i8*, i8** %".58", i64 %".50"
  store i8* %".55", i8** %".59"
  %".61" = add i64 %".50", 1
  store i64 %".61", i64* %"rps_i"
  br label %"rps_check"
rps_done:
  %".64" = getelementptr {i64, i64, i8*}, {i64, i64, i8*}* %".17", i32 0, i32 0
  store i64 %".14", i64* %".64"
  ret void
rps_bad_tag:
  %".67" = getelementptr [27 x i8], [27 x i8]* @"str.TypeError_3a_20expected_20a_20list", i32 0, i32 0
  call void @"silu_panic"(i8* %".67")
  unreachable
}

define void @"rawdict_replace_from_pydict_int"(i8* %".1", {i32, i8*}* %".2", i64 %".3")
{
entry:
  %".5" = icmp eq {i32, i8*}* %".2", null
  br i1 %".5", label %"rdi_bad_tag", label %"rdi_is_dict"
rdi_is_dict:
  %".7" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 0
  %".8" = load i32, i32* %".7"
  %".9" = icmp eq i32 %".8", 5
  br i1 %".9", label %"rdi_ok", label %"rdi_bad_tag"
rdi_ok:
  %".11" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 1
  %".12" = load i8*, i8** %".11"
  %".13" = bitcast i8* %".12" to {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}*
  %".14" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".13", i32 0, i32 0
  %".15" = load i64, i64* %".14"
  %".16" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".13", i32 0, i32 1
  %".17" = load i64, i64* %".16"
  %".18" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".13", i32 0, i32 2
  %".19" = load i64, i64* %".18"
  %".20" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".13", i32 0, i32 3
  %".21" = load i64*, i64** %".20"
  %".22" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".13", i32 0, i32 4
  %".23" = load [0 x {{i32, i8*}*, {i32, i8*}*}]*, [0 x {{i32, i8*}*, {i32, i8*}*}]** %".22"
  %".24" = bitcast [0 x {{i32, i8*}*, {i32, i8*}*}]* %".23" to {{i32, i8*}*, {i32, i8*}*}*
  call void @"rawdict_clear"(i8* %".1")
  %"rdi_i" = alloca i64
  store i64 0, i64* %"rdi_i"
  br label %"rdi_check"
rdi_check:
  %".28" = load i64, i64* %"rdi_i"
  %".29" = icmp slt i64 %".28", %".17"
  br i1 %".29", label %"rdi_body", label %"rdi_done"
rdi_body:
  %".31" = getelementptr {{i32, i8*}*, {i32, i8*}*}, {{i32, i8*}*, {i32, i8*}*}* %".24", i64 %".28"
  %".32" = getelementptr {{i32, i8*}*, {i32, i8*}*}, {{i32, i8*}*, {i32, i8*}*}* %".31", i32 0, i32 0
  %".33" = load {i32, i8*}*, {i32, i8*}** %".32"
  %".34" = getelementptr {{i32, i8*}*, {i32, i8*}*}, {{i32, i8*}*, {i32, i8*}*}* %".31", i32 0, i32 1
  %".35" = load {i32, i8*}*, {i32, i8*}** %".34"
  %".36" = icmp eq {i32, i8*}* %".33", null
  br i1 %".36", label %"rdi_step", label %"rdi_key_tag"
rdi_key_tag:
  %".38" = getelementptr {i32, i8*}, {i32, i8*}* %".33", i32 0, i32 0
  %".39" = load i32, i32* %".38"
  %".40" = icmp eq i32 %".39", 0
  %".41" = icmp eq i32 %".39", 3
  %".42" = or i1 %".40", %".41"
  br i1 %".42", label %"rdi_key_word", label %"rdi_bad_key"
rdi_key_word:
  %".44" = getelementptr {i32, i8*}, {i32, i8*}* %".33", i32 0, i32 1
  %".45" = load i8*, i8** %".44"
  %".46" = bitcast i8* %".45" to i64*
  %".47" = load i64, i64* %".46"
  %".48" = icmp eq i64 %".3", 0
  br i1 %".48", label %"rdi_int_tag", label %"rdi_float"
rdi_int_tag:
  %".54" = getelementptr {i32, i8*}, {i32, i8*}* %".35", i32 0, i32 0
  %".55" = load i32, i32* %".54"
  %".56" = icmp eq i32 %".55", 0
  %".57" = icmp eq i32 %".55", 3
  %".58" = or i1 %".56", %".57"
  br i1 %".58", label %"rdi_int", label %"rdi_bad_val"
rdi_int:
  %".60" = getelementptr {i32, i8*}, {i32, i8*}* %".35", i32 0, i32 1
  %".61" = load i8*, i8** %".60"
  %".62" = bitcast i8* %".61" to i64*
  %".63" = load i64, i64* %".62"
  call void @"rawdict_set"(i8* %".1", i64 %".47", i64 %".63")
  br label %"rdi_step"
rdi_float:
  %".50" = call double @"unbox_float"({i32, i8*}* %".35")
  %".51" = bitcast double %".50" to i64
  call void @"rawdict_set"(i8* %".1", i64 %".47", i64 %".51")
  br label %"rdi_step"
rdi_step:
  %".66" = add i64 %".28", 1
  store i64 %".66", i64* %"rdi_i"
  br label %"rdi_check"
rdi_done:
  ret void
rdi_bad_tag:
  %".70" = getelementptr [27 x i8], [27 x i8]* @"str.TypeError_3a_20expected_20a_20dict", i32 0, i32 0
  call void @"silu_panic"(i8* %".70")
  unreachable
rdi_bad_key:
  %".73" = getelementptr [36 x i8], [36 x i8]* @"str.TypeError_3a_20expected_20an_20int_20dict_20key", i32 0, i32 0
  call void @"silu_panic"(i8* %".73")
  unreachable
rdi_bad_val:
  %".76" = getelementptr [33 x i8], [33 x i8]* @"str.TypeError_3a_20expected_20an_20int_20value", i32 0, i32 0
  call void @"silu_panic"(i8* %".76")
  unreachable
}

@"str.TypeError_3a_20expected_20a_20dict" = constant [27 x i8] c"TypeError: expected a dict\00"
@"str.TypeError_3a_20expected_20an_20int_20dict_20key" = constant [36 x i8] c"TypeError: expected an int dict key\00"
define void @"rawdict_replace_from_pydict_str"(i8* %".1", {i32, i8*}* %".2", i64 %".3")
{
entry:
  %".5" = icmp eq {i32, i8*}* %".2", null
  br i1 %".5", label %"rds_bad_tag", label %"rds_is_dict"
rds_is_dict:
  %".7" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 0
  %".8" = load i32, i32* %".7"
  %".9" = icmp eq i32 %".8", 5
  br i1 %".9", label %"rds_ok", label %"rds_bad_tag"
rds_ok:
  %".11" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 1
  %".12" = load i8*, i8** %".11"
  %".13" = bitcast i8* %".12" to {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}*
  %".14" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".13", i32 0, i32 0
  %".15" = load i64, i64* %".14"
  %".16" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".13", i32 0, i32 1
  %".17" = load i64, i64* %".16"
  %".18" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".13", i32 0, i32 2
  %".19" = load i64, i64* %".18"
  %".20" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".13", i32 0, i32 3
  %".21" = load i64*, i64** %".20"
  %".22" = getelementptr {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}, {i64, i64, i64, i64*, [0 x {{i32, i8*}*, {i32, i8*}*}]*}* %".13", i32 0, i32 4
  %".23" = load [0 x {{i32, i8*}*, {i32, i8*}*}]*, [0 x {{i32, i8*}*, {i32, i8*}*}]** %".22"
  %".24" = bitcast [0 x {{i32, i8*}*, {i32, i8*}*}]* %".23" to {{i32, i8*}*, {i32, i8*}*}*
  call void @"rawdict_str_clear"(i8* %".1")
  %"rds_i" = alloca i64
  store i64 0, i64* %"rds_i"
  br label %"rds_check"
rds_check:
  %".28" = load i64, i64* %"rds_i"
  %".29" = icmp slt i64 %".28", %".17"
  br i1 %".29", label %"rds_body", label %"rds_done"
rds_body:
  %".31" = getelementptr {{i32, i8*}*, {i32, i8*}*}, {{i32, i8*}*, {i32, i8*}*}* %".24", i64 %".28"
  %".32" = getelementptr {{i32, i8*}*, {i32, i8*}*}, {{i32, i8*}*, {i32, i8*}*}* %".31", i32 0, i32 0
  %".33" = load {i32, i8*}*, {i32, i8*}** %".32"
  %".34" = getelementptr {{i32, i8*}*, {i32, i8*}*}, {{i32, i8*}*, {i32, i8*}*}* %".31", i32 0, i32 1
  %".35" = load {i32, i8*}*, {i32, i8*}** %".34"
  %".36" = icmp eq {i32, i8*}* %".33", null
  br i1 %".36", label %"rds_step", label %"rds_key"
rds_key:
  %".38" = call i8* @"pystr_to_rawstr"({i32, i8*}* %".33")
  %".39" = icmp eq i64 %".3", 0
  br i1 %".39", label %"rds_int_tag", label %"rds_kind"
rds_int_tag:
  %".51" = getelementptr {i32, i8*}, {i32, i8*}* %".35", i32 0, i32 0
  %".52" = load i32, i32* %".51"
  %".53" = icmp eq i32 %".52", 0
  %".54" = icmp eq i32 %".52", 3
  %".55" = or i1 %".53", %".54"
  br i1 %".55", label %"rds_int", label %"rds_bad_val"
rds_int:
  %".57" = getelementptr {i32, i8*}, {i32, i8*}* %".35", i32 0, i32 1
  %".58" = load i8*, i8** %".57"
  %".59" = bitcast i8* %".58" to i64*
  %".60" = load i64, i64* %".59"
  call void @"rawdict_str_set"(i8* %".1", i8* %".38", i64 %".60")
  br label %"rds_free_key"
rds_kind:
  %".41" = icmp eq i64 %".3", 1
  br i1 %".41", label %"rds_float", label %"rds_str"
rds_float:
  %".43" = call double @"unbox_float"({i32, i8*}* %".35")
  %".44" = bitcast double %".43" to i64
  call void @"rawdict_str_set"(i8* %".1", i8* %".38", i64 %".44")
  br label %"rds_free_key"
rds_str:
  %".47" = call i8* @"pystr_to_rawstr"({i32, i8*}* %".35")
  %".48" = ptrtoint i8* %".47" to i64
  call void @"rawdict_str_set"(i8* %".1", i8* %".38", i64 %".48")
  br label %"rds_free_key"
rds_free_key:
  call void @"rawstr_free"(i8* %".38")
  br label %"rds_step"
rds_step:
  %".65" = add i64 %".28", 1
  store i64 %".65", i64* %"rds_i"
  br label %"rds_check"
rds_done:
  ret void
rds_bad_tag:
  %".69" = getelementptr [27 x i8], [27 x i8]* @"str.TypeError_3a_20expected_20a_20dict", i32 0, i32 0
  call void @"silu_panic"(i8* %".69")
  unreachable
rds_bad_val:
  %".72" = getelementptr [33 x i8], [33 x i8]* @"str.TypeError_3a_20expected_20an_20int_20value", i32 0, i32 0
  call void @"silu_panic"(i8* %".72")
  unreachable
}

define i8* @"pydict_to_rawdict_ii"({i32, i8*}* %".1")
{
entry:
  %".3" = call i8* @"rawdict_new"()
  call void @"rawdict_replace_from_pydict_int"(i8* %".3", {i32, i8*}* %".1", i64 0)
  ret i8* %".3"
}

define i8* @"pydict_to_rawdict_if"({i32, i8*}* %".1")
{
entry:
  %".3" = call i8* @"rawdict_new"()
  call void @"rawdict_replace_from_pydict_int"(i8* %".3", {i32, i8*}* %".1", i64 1)
  ret i8* %".3"
}

define i8* @"pydict_to_rawdict_si"({i32, i8*}* %".1")
{
entry:
  %".3" = call i8* @"rawdict_new"()
  call void @"rawdict_replace_from_pydict_str"(i8* %".3", {i32, i8*}* %".1", i64 0)
  ret i8* %".3"
}

define i8* @"pydict_to_rawdict_sf"({i32, i8*}* %".1")
{
entry:
  %".3" = call i8* @"rawdict_new"()
  call void @"rawdict_replace_from_pydict_str"(i8* %".3", {i32, i8*}* %".1", i64 1)
  ret i8* %".3"
}

define i8* @"pydict_to_rawdict_ss"({i32, i8*}* %".1")
{
entry:
  %".3" = call i8* @"rawdict_new"()
  call void @"rawdict_replace_from_pydict_str"(i8* %".3", {i32, i8*}* %".1", i64 2)
  ret i8* %".3"
}

define void @"pyobj_pow_check"({i32, i8*}* %".1", {i32, i8*}* %".2")
{
entry:
  %".4" = icmp ne {i32, i8*}* %".1", null
  br i1 %".4", label %"pow_base_tag", label %"pow_bad"
pow_base_tag:
  %".6" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 0
  %".7" = load i32, i32* %".6"
  %".8" = icmp eq i32 %".7", 0
  %".9" = icmp eq i32 %".7", 1
  %".10" = icmp eq i32 %".7", 3
  %".11" = or i1 %".9", %".10"
  %".12" = or i1 %".8", %".11"
  br i1 %".12", label %"pow_exp_null", label %"pow_bad"
pow_exp_null:
  %".14" = icmp ne {i32, i8*}* %".2", null
  br i1 %".14", label %"pow_exp_tag", label %"pow_bad"
pow_exp_tag:
  %".16" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 0
  %".17" = load i32, i32* %".16"
  %".18" = icmp eq i32 %".17", 0
  %".19" = icmp eq i32 %".17", 1
  %".20" = icmp eq i32 %".17", 3
  %".21" = or i1 %".19", %".20"
  %".22" = or i1 %".18", %".21"
  br i1 %".22", label %"pow_ok", label %"pow_bad"
pow_ok:
  ret void
pow_bad:
  %".25" = call i8* @"pyobj_type_name"({i32, i8*}* %".2")
  %".26" = getelementptr [70 x i8], [70 x i8]* @"str.TypeError_3a_20unsupported_20operand_20type_28s_29_20for_20_2a_2a_20or_20pow_28_29_3a_20_27_25s_27_20and_20_27_25s_27", i32 0, i32 0
  call void @"pyobj_panic_fmt"({i32, i8*}* %".1", i8* %".26", i8* %".25")
  unreachable
}

@"str.TypeError_3a_20unsupported_20operand_20type_28s_29_20for_20_2a_2a_20or_20pow_28_29_3a_20_27_25s_27_20and_20_27_25s_27" = constant [70 x i8] c"TypeError: unsupported operand type(s) for ** or pow(): '%s' and '%s'\00"
define {i32, i8*}* @"pyobj_pow"({i32, i8*}* %".1", {i32, i8*}* %".2")
{
entry:
  call void @"pyobj_pow_check"({i32, i8*}* %".1", {i32, i8*}* %".2")
  %".5" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 0
  %".6" = load i32, i32* %".5"
  %".7" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 0
  %".8" = load i32, i32* %".7"
  %".9" = icmp eq i32 %".8", 1
  br i1 %".9", label %"pow_float", label %"pow_exp_int"
pow_exp_int:
  %".11" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 1
  %".12" = load i8*, i8** %".11"
  %".13" = bitcast i8* %".12" to i64*
  %".14" = load i64, i64* %".13"
  %".15" = icmp eq i32 %".6", 1
  %".16" = icmp slt i64 %".14", 0
  %".17" = or i1 %".15", %".16"
  br i1 %".17", label %"pow_float", label %"pow_int"
pow_float:
  %".19" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".20" = load i8*, i8** %".19"
  %".21" = bitcast i8* %".20" to double*
  %".22" = load double, double* %".21"
  %".23" = bitcast i8* %".20" to i64*
  %".24" = load i64, i64* %".23"
  %".25" = sitofp i64 %".24" to double
  %".26" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 0
  %".27" = load i32, i32* %".26"
  %".28" = icmp eq i32 %".27", 1
  %".29" = select  i1 %".28", double %".22", double %".25"
  %".30" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 1
  %".31" = load i8*, i8** %".30"
  %".32" = bitcast i8* %".31" to double*
  %".33" = load double, double* %".32"
  %".34" = bitcast i8* %".31" to i64*
  %".35" = load i64, i64* %".34"
  %".36" = sitofp i64 %".35" to double
  %".37" = getelementptr {i32, i8*}, {i32, i8*}* %".2", i32 0, i32 0
  %".38" = load i32, i32* %".37"
  %".39" = icmp eq i32 %".38", 1
  %".40" = select  i1 %".39", double %".33", double %".36"
  %".41" = call double @"float_pow_checked"(double %".29", double %".40")
  %".42" = call {i32, i8*}* @"create_float"(double %".41")
  ret {i32, i8*}* %".42"
pow_int:
  %".44" = getelementptr {i32, i8*}, {i32, i8*}* %".1", i32 0, i32 1
  %".45" = load i8*, i8** %".44"
  %".46" = bitcast i8* %".45" to i64*
  %".47" = load i64, i64* %".46"
  %".48" = call i64 @"int_pow_checked"(i64 %".47", i64 %".14")
  %".49" = call {i32, i8*}* @"create_int"(i64 %".48")
  ret {i32, i8*}* %".49"
}
