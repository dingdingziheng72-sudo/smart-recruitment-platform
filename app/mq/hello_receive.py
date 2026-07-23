import pika

connection = pika.BlockingConnection(pika.ConnectionParameters('localhost'))
channel = connection.channel()

channel.queue_declare(queue='hello')

# 回调函数：收到消息时自动调用
def callback(ch, method, properties, body):
    print(f" [x] Received {body}")

# 告诉 RabbitMQ 从 'hello' 队列拿消息
channel.basic_consume(queue='hello',
                      on_message_callback=callback,
                      auto_ack=True)   # 自动确认（消息一旦被 RabbitMQ 发送给消费者，就立即从队列中删除）

print(' [*] Waiting for messages. To exit press CTRL+C')
channel.start_consuming()