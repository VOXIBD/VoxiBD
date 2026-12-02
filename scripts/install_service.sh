#!/bin/bash

sudo cp /home/usuario/VoxiBD/config/service/transcripcion-voxibd.service /etc/systemd/system

sudo systemctl daemon-reload

sudo systemctl enable transcripcion-voxibd.service

sudo systemctl start transcripcion-voxibd.service

echo "Servicio transcripcion instalado".
