import os
import argparse
import socket
import shutil
import tempfile
import time
import zlib
from multiprocessing import Pool, cpu_count
from glob import glob

NUM_BUCKETS = 256  # количество частей, на которые разобьем файл
BUFFER_SIZE = 1024 * 1024  # размер буфера чтения == 1 МБ
IPV6_SIZE = 16  # размер ipv6 в байтах == 128 бит

def parse_args():
    parser = argparse.ArgumentParser()
    parser.add_argument('input_file')
    parser.add_argument('output_file')
    return parser.parse_args()

def get_bucket_index(ip_bytes):
    """
    Функция определения номера корзины для ip адреса используя Adler32 checksum
    """
    return (zlib.adler32(ip_bytes) & 0xffffffff) % NUM_BUCKETS

def process_bucket_file(filepath):
    """
    функция для обработки одного временного файла
    загружает ip в set, возвращает количество уникальных
    """
    unique_ips = set()
    with open(filepath, 'rb') as f:
        while True:
            data = f.read()
            if not data:
                break
            
            count = len(data) // IPV6_SIZE
            for i in range(count):
                offset = i * IPV6_SIZE
                ip_bytes = data[offset : offset + IPV6_SIZE]
                unique_ips.add(ip_bytes)
    
    return len(unique_ips)

def main():
    args = parse_args()
    
    start_time = time.time()

    # cоздаем временную директорию для бакетов
    temp_dir = tempfile.mkdtemp(prefix="ipv6_sorter_")

    bucket_files = []
    # открываем файлы в бинарном режиме 'wb' с буферизацией
    bucket_files = [open(os.path.join(temp_dir, f"bucket_{i}.bin"), 'wb', buffering=1024*1024) 
                    for i in range(NUM_BUCKETS)]
    
    # использую socket.inet_pton, так как он в разы быстрее ipaddress.IPv6Address
    # и сразу возвращает канонические 16 байт
    inet_pton = socket.inet_pton
    af_inet6 = socket.AF_INET6
            
    with open(args.input_file, 'r', encoding='utf-8', buffering=BUFFER_SIZE) as infile:
        for line in infile:
            line = line.strip()
            
            # преобразоваю в 16 байт
            ip_bytes = inet_pton(af_inet6, line)
            
            # определяю корзину
            bucket_idx = ip_bytes[0] % NUM_BUCKETS
            
            # пишу в файл
            bucket_files[bucket_idx].write(ip_bytes)
    
    for f in bucket_files:
        f.close()

    total_unique = 0
    
    # получаем список созданных файлов
    temp_files = glob(os.path.join(temp_dir, "bucket_*.bin"))

    # сделаем проверку, что хэширование отработало хорошо и бакеты равномерные
    sizes = [os.path.getsize(file) for file in temp_files]
    avg_size = sum(sizes) / len(sizes)
    max_size = max(sizes)
    min_size = min(sizes)
    print(f"распределение байт среднее={avg_size/1024:.1f}KB, минимальное={min_size/1024:.1f}KB, максимальнон={max_size/1024:.1f}KB")
    
    # использую multiprocessing
    with Pool(processes=cpu_count()) as pool:
        results = pool.map(process_bucket_file, temp_files)
        total_unique = sum(results)

    # удаляем временные файлы
    shutil.rmtree(temp_dir)
    
    end_time = time.time()
    print(f"потратили {end_time - start_time:.2f} секунд")
    print(f"вышло уникальных ipv6 адресов: {total_unique}")

    # записываю результат
    with open(args.output_file, 'w') as f:
        f.write(str(total_unique))

if __name__ == "__main__":
    main()
