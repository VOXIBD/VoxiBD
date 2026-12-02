#!/bin/bash

sudo cp /home/usuario/VoxiBD/config/service/transcripcion-voxibd.service /etc/systemd/system

sudo systemctl daemon-reload

sudo systemctl enable voxibd.service

sudo systemctl start voxibd.service

echo "Servicio transcripcion instalado".
