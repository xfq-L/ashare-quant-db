##1.检查是否有标点符
##2.检查缩进是否正确
##3.检查拼写是否正确？

temp = input("猜猜心里想的数字")
guess = int(temp)
if guess == 8:
    print("猜对啦！","，但是没有奖励")
else:
    print("猜错啦！")
print("游戏结束")


##BIF内置函数
dir(__builtins__)


"""
df = input("请输入本次数学考试成绩")
guess = int(df)
if guess == 100:
    print("无敌！")
else:
    print("继续努力！！")
    print("结束")
"""
