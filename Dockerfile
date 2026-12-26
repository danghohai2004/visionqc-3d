# Dựng gói .deb, rồi cài chính gói đó vào một Ubuntu sạch: ảnh Docker chạy được nghĩa là gói cài được.
FROM ubuntu:24.04 AS build
RUN apt-get update && apt-get install -y --no-install-recommends \
    cmake dpkg-dev file g++ make pkg-config libeigen3-dev libflann-dev libopencv-dev
WORKDIR /src
COPY LICENSE .
COPY cpp cpp
RUN cmake -S cpp -B build -DBUILD_TESTING=OFF && cmake --build build -j4 --target package

FROM ubuntu:24.04
COPY --from=build /src/build/*.deb /tmp/
RUN apt-get update && apt-get install -y --no-install-recommends /tmp/*.deb \
    && rm -rf /tmp/*.deb /var/lib/apt/lists/* \
    && install -d -o ubuntu /data
USER ubuntu
WORKDIR /data
ENTRYPOINT ["visionqc"]
CMD ["demo"]
