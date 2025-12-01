"""
这是一个多行注释
"""
# print输出字面量
666
3.14
"许枫起"
print("梦开始的地方")



"""
代码中固定的值称为字面量
"""
"""print语句对字面量进行输出 """

# 单行注释
print("13.14")
print("梦开始的地方")
print("梦开始的地方")

"""print(内容1,内容2,......)可分段输出很多


"""

# 定义一个变量
sum = 100.0
print("钱包还有",sum,"元")
# 购买第一个物品，花费10元
sum = sum - 10
print("钱包还有",sum,"元")
# 制作一个定时小程序，每隔一小时输出一下钱包的余额
time = 9
print("现在是下午",time,"点","钱包余额",sum,"元")
sum = sum - 5
time = time + 1
print("现在是下午",time,"点","钱包余额",sum,"元")
time = time + 1
print("现在是下午",time,"点","钱包余额",sum,"元")
# 以下是type的用法，查看字面量类型
print(type("梦开始的地方"))
print(type(123456789))
print(type(13.1415926535))
print(type(time))
print(type(sum))
print("----------------------")
string_type = type("梦开始的地方")
int_type1 = type(100)
float_type2 = type(13.14)
time_type3 = type(time)
sum_type4 = type(sum)
print(int_type1)
print(float_type2)
print(time_type3)
print(sum_type4)

print("===============================================")
# 将数字类型转换成字符串！
num_str = str(25)
print(type(num_str),num_str)
# 将浮点型数据转换为字符串
float_str = str(12.34)
print(type(float_str),float_str)
# 将字符串转为整数
num_int = int("25")
print(type(num_int),num_int)
num2_float = float(25.00)
print(type(num2_float),num2_float)
# 任何字面量可由str()转换成字符串,但是只有字符串全是数字时，才可转为这三种类型

# 整数和浮点型转换
num3_int = int(26.987655)
print(type(num3_int),num3_int)

num4_float = float(14)
print(type(num4_float),num4_float)


print("===============================================")





# 标识符命名原则：只能使用中英，_和数字，且不推荐使用中文，不能以数字开头
# 标识符大小写严格区分，避开关键词


# 运算符演示
print("1 + 1 =",1+1)
print("9 // 4 =",9//4)
print("2 ** 4 =",2**4)


#复合运算符、
score = 326
score += 2
print("score += ",score)
score -= 8
print("score -= ",score)
score *= 2
print("score *= 2)",score)
score /= 2
print("score /= 2)",score)
score %= 11
print("score %= ",score)
score = 5
score //=2
print("score //=",score)


print("===============================================")
# 字符串定义法
name1 = 'lyw'
name2 = "xfq"
name3 = """许枫起"""
print(name1,name2,name3)
"""name4
 =

"""
# 如果字符串包含引号，尽量避免相同或者用转义字符\
name1 = "\"许枫起\""
print(name1)
name2 = '"许枫起"'
print(name2)