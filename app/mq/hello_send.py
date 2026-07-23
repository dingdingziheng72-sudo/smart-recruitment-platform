import pika

# 1. 建立连接
connection = pika.BlockingConnection(pika.ConnectionParameters('localhost'))
channel = connection.channel()

# 2. 声明队列（如果队列不存在则创建，保证了幂等性）
channel.queue_declare(queue='hello')

# 3. 发布消息
channel.basic_publish(exchange='',       # 默认交换机
                      routing_key='hello',  # 队列名
                      body='Hello World!')
print(" [x] Sent 'Hello World!'")

# 4. 关闭连接
connection.close()

